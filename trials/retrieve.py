"""Storage and search in Postgres. Filters are SQL conditions on the trial, applied before vectors are compared."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import psycopg
from psycopg.rows import dict_row

from .llm import Embedder
from .normalise import Trial, chunks, normalise
from .plan import Filters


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
                nct_id text PRIMARY KEY, status text NOT NULL, phases text[] NOT NULL, data jsonb NOT NULL)""")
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
            self.conn.execute("INSERT INTO trials VALUES (%s, %s, %s, %s)", (t.nct_id, t.status, list(t.phases), json.dumps(asdict(t))))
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
            # a plain substring of a listed condition; strpos, so % and _ in it mean themselves
            where += " AND EXISTS (SELECT 1 FROM jsonb_array_elements_text(t.data->'conditions') x WHERE strpos(lower(x), lower(%s)) > 0)"
            args.append(condition)
        return self.conn.execute(f"SELECT count(*) FROM trials t WHERE {where}", args).fetchone()[0]

    def countries(self) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT DISTINCT country FROM trial_countries ORDER BY 1")]

    def get(self, nct_id: str) -> Trial | None:
        row = self.conn.execute("SELECT data FROM trials WHERE nct_id = %s", (nct_id.upper(),)).fetchone()
        return _trial(row[0]) if row else None

    def search(self, query: str, f: Filters, limit: int = 8, passages: int = 3) -> list[Hit]:
        where, args = _where(f)
        # A named trial is wanted whatever its wording scores.
        floor = -1.0 if f.nct_ids else self.embedder.min_score
        qv = _vec(self.embedder.embed([query])[0])
        sql = f"""
            WITH allowed AS MATERIALIZED (SELECT t.nct_id, t.data FROM trials t WHERE {where}),
            scored AS (
                SELECT c.nct_id, c.text, 1 - (c.embedding <=> %s::vector) AS score
                FROM chunks c JOIN allowed USING (nct_id)),
            ranked AS (
                SELECT *, row_number() OVER (PARTITION BY nct_id ORDER BY score DESC, text) AS n FROM scored)
            SELECT a.nct_id, a.data, max(r.score) AS score, array_agg(r.text ORDER BY r.score DESC, r.text) AS passages
            FROM ranked r JOIN allowed a USING (nct_id)
            WHERE r.n <= %s GROUP BY a.nct_id, a.data HAVING max(r.score) >= %s
            ORDER BY score DESC, a.nct_id LIMIT %s"""
        with self.conn.cursor(row_factory=dict_row) as cur:
            rows = cur.execute(sql, [*args, qv, passages, floor, limit]).fetchall()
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
