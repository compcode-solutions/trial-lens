"""Storage and search in Postgres. Filters are SQL conditions on the trial, applied before vectors are compared."""
from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass

import psycopg
from psycopg.rows import dict_row

from .llm import Embedder
from .normalise import Trial, chunks, normalise
from .plan import Filters, affirmed, topic

# Words that say "a question about trials", not what the trial is about. Postgres drops "the", "for" and the like itself.
_ASKING = set("trial trials study studies studied studying test tests tested testing use uses used using look looks looking record records early currently open opened available people person patient patients participant participants adult adults treat treats treated cure cures treatment treatments measure measures show tell list find give compare compares many also still yet exist there".split())
MIN_COVERAGE = 0.6  # share of the question's words, rare ones counting more, that a record must hold


# One wording for a listed condition and for the one asked about: T2DM, "Type II" and "Type2" are type 2, and the
# registry's own index says "Breast Neoplasms" for breast cancer.
_SAME_WORDS = r"""regexp_replace(regexp_replace(regexp_replace({}, '\mT2DM?\M', 'type 2 diabetes', 'gi'),
    '\mtype\s*(ii|2)\M', 'type 2', 'gi'), '\mneoplasms?\M', 'cancer', 'gi')"""


class EmbedderMismatch(RuntimeError):
    """The stored vectors came from another embedding model; comparing them would give nonsense, not an error."""


@dataclass(frozen=True)
class Hit:
    trial: Trial
    score: float
    passages: tuple[str, ...]


def _vec(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in v) + "]"


class Store:
    def __init__(self, conn: psycopg.Connection, embedder: Embedder):
        self.conn, self.embedder = conn, embedder

    def init(self) -> None:
        with self.conn.transaction():
            self.conn.execute("SELECT pg_advisory_xact_lock(225)")  # two starts at once must not race on CREATE
            self.conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            self.conn.execute("CREATE TABLE IF NOT EXISTS index_meta (one boolean PRIMARY KEY DEFAULT true CHECK (one), embedder text NOT NULL, dim int NOT NULL)")
            self.conn.execute("""CREATE TABLE IF NOT EXISTS trials (
                nct_id text PRIMARY KEY, status text NOT NULL, phases text[] NOT NULL, data jsonb NOT NULL, words tsvector NOT NULL)""")
            self.conn.execute("CREATE INDEX IF NOT EXISTS trials_words ON trials USING gin (words)")
            self.conn.execute("""CREATE TABLE IF NOT EXISTS trial_countries (
                nct_id text NOT NULL REFERENCES trials ON DELETE CASCADE, country text NOT NULL, statuses text[] NOT NULL,
                PRIMARY KEY (nct_id, country))""")
            # No approximate vector index on purpose: at a few thousand trials an exact scan of the filtered
            # rows is fast, and an HNSW index can return too few rows once filters are applied.
            self.conn.execute(f"""CREATE TABLE IF NOT EXISTS chunks (
                nct_id text NOT NULL REFERENCES trials ON DELETE CASCADE, kind text NOT NULL, ordinal int NOT NULL,
                text text NOT NULL, embedding vector({int(self.embedder.dim)}) NOT NULL, PRIMARY KEY (nct_id, kind, ordinal))""")
            self.conn.execute("CREATE INDEX IF NOT EXISTS trial_countries_country ON trial_countries (country)")
            self.conn.execute("INSERT INTO index_meta (embedder, dim) VALUES (%s, %s) ON CONFLICT DO NOTHING", (self.embedder.name, self.embedder.dim))
            row = self.conn.execute("SELECT embedder, dim FROM index_meta").fetchone()
        if tuple(row) != (self.embedder.name, self.embedder.dim):
            raise EmbedderMismatch(f"records were indexed with {row[0]} ({row[1]}), the app is set to {self.embedder.name} ({self.embedder.dim}); re-index into an empty database")

    def upsert(self, t: Trial) -> None:
        """Replace everything stored for this trial, so running the import twice changes nothing."""
        parts = chunks(t)
        vectors = self.embedder.embed([c.text for c in parts])
        with self.conn.transaction():
            self.conn.execute("DELETE FROM trials WHERE nct_id = %s", (t.nct_id,))
            # Eligibility text is left out of the word match: it names every illness that keeps someone out.
            self.conn.execute("INSERT INTO trials VALUES (%s, %s, %s, %s, to_tsvector('english', %s))", (t.nct_id, t.status, list(t.phases), json.dumps(asdict(t)),
                affirmed("\n".join([t.title, *t.conditions, *t.interventions, t.summary, *t.outcomes]))[:200_000]))
            with self.conn.cursor() as cur:
                cur.executemany("INSERT INTO trial_countries VALUES (%s, %s, %s)", [(t.nct_id, c, list(s)) for c, s in t.countries.items()])
                cur.executemany("INSERT INTO chunks VALUES (%s, %s, %s, %s, %s::vector)",
                                [(c.nct_id, c.kind, c.ordinal, c.text, _vec(v)) for c, v in zip(parts, vectors, strict=True)])

    def ingest(self, studies: list[dict]) -> dict:
        """Import raw API studies. One bad record is reported and skipped; it does not stop the rest."""
        bad: list[str] = []
        done = 0
        for s in studies:
            try:
                t = normalise(s)
            except (ValueError, AttributeError, TypeError) as err:
                bad.append(str(err))
                continue
            self.upsert(t)
            done += 1
        return {"stored": done, "skipped": bad}

    def count(self) -> int:
        return self.conn.execute("SELECT count(*) FROM trials").fetchone()[0]

    def count_where(self, f: Filters, condition: str | None = None) -> int:
        where, args = _where(f)
        if condition:
            # Every word of it in one listed condition, in any order: the registry writes "Diabetes Mellitus, Type 2"
            # as often as "Type 2 Diabetes", and a substring counted only the second.
            where += f""" AND EXISTS (SELECT 1 FROM jsonb_array_elements_text(t.data->'conditions') x
                WHERE to_tsvector('english', {_SAME_WORDS.format("x")}) @@ plainto_tsquery('english', {_SAME_WORDS.format("%s::text")}))"""
            args.append(condition)
        return self.conn.execute(f"SELECT count(*) FROM trials t WHERE {where}", args).fetchone()[0]

    def countries(self) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT DISTINCT country FROM trial_countries ORDER BY 1")]

    def get(self, nct_id: str) -> Trial | None:
        row = self.conn.execute("SELECT data FROM trials WHERE nct_id = %s", (nct_id.upper(),)).fetchone()
        return _trial(row[0]) if row else None

    def _terms(self, query: str) -> list[tuple[str, float]]:
        """(word as Postgres stems it, weight). A word few records hold weighs more; one no record holds weighs most,
        so "malaria vaccine" is not answered with other vaccines."""
        words = re.sub(r"[^\w'’-]+", " ", topic(query, self.countries())).split()
        text = " ".join(w for w in words if w.lower() not in _ASKING)
        rows = self.conn.execute("""SELECT w, (SELECT count(*) FROM trials WHERE words @@ quote_literal(w)::tsquery), (SELECT count(*) FROM trials)
            FROM unnest(tsvector_to_array(to_tsvector('english', %s))) w""", (text,)).fetchall()
        return [(w, math.log(1 + total / (1 + n))) for w, n, total in rows]

    def search(self, query: str, f: Filters, limit: int = 8, passages: int = 3) -> list[Hit]:
        """A record is relevant when it holds enough of the question's words, or when its meaning is close enough
        (a real embedding model only). Both scores order the result."""
        where, args = _where(f)
        terms = [] if f.nct_ids else self._terms(query)
        if not terms and not f.any:
            return []
        # A named trial, or "which trials are recruiting in India?", is settled by the filters alone.
        floor = MIN_COVERAGE if terms else 0.0
        qv = _vec(self.embedder.embed([query])[0])
        sql = f"""
            WITH allowed AS MATERIALIZED (
                SELECT t.nct_id, t.data, coalesce((SELECT sum(q.weight) FROM unnest(%s::text[], %s::float8[]) q(w, weight)
                    WHERE t.words @@ quote_literal(q.w)::tsquery) / %s, 0) AS cover
                FROM trials t WHERE {where}),
            scored AS (
                SELECT c.nct_id, c.text, 1 - (c.embedding <=> %s::vector) AS score
                FROM chunks c JOIN allowed USING (nct_id)),
            ranked AS (
                SELECT *, row_number() OVER (PARTITION BY nct_id ORDER BY score DESC, text) AS n FROM scored)
            SELECT a.nct_id, a.data, a.cover + max(r.score) AS score, array_agg(r.text ORDER BY r.score DESC, r.text) AS passages
            FROM ranked r JOIN allowed a USING (nct_id)
            WHERE r.n <= %s GROUP BY a.nct_id, a.data, a.cover HAVING a.cover >= %s OR max(r.score) >= %s
            ORDER BY score DESC, a.nct_id LIMIT %s"""
        weights = [w for _, w in terms]
        with self.conn.cursor(row_factory=dict_row) as cur:
            rows = cur.execute(sql, [[w for w, _ in terms], weights, sum(weights) or 1.0, *args, qv, passages, floor, self.embedder.min_score, limit]).fetchall()
        return [Hit(_trial(r["data"]), float(r["score"]), tuple(r["passages"])) for r in rows]


def _where(f: Filters) -> tuple[str, list]:
    parts, args = ["true"], []
    if f.nct_ids:
        parts.append("t.nct_id = ANY(%s)")
        args.append(list(f.nct_ids))
    if f.phases:
        parts.append("t.phases && %s::text[]")
        args.append(list(f.phases))
    if f.status:
        parts.append("t.status = %s")
        args.append(f.status)
    if f.country:
        # "Recruiting in India" needs a site in India that is recruiting. Sites without a status of their
        # own (closed trials) follow the trial's status.
        site = " AND (c.statuses = '{}' OR %s = ANY(c.statuses))" if f.status else ""
        parts.append(f"EXISTS (SELECT 1 FROM trial_countries c WHERE c.nct_id = t.nct_id AND c.country = %s{site})")
        args += [f.country, *([f.status] if f.status else [])]
    return " AND ".join(parts), args


def _trial(d: dict) -> Trial:
    tuples = ("phases", "conditions", "interventions", "outcomes")
    return Trial(**{**d, **{k: tuple(d[k]) for k in tuples}, "countries": {c: tuple(s) for c, s in d["countries"].items()}})
