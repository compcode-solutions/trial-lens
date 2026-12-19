"""Score the 40 frozen questions: python evals/run.py [--baseline old.json] [--check] [--write]

Without a language-model key a stand-in writer is used: it cites every record it is shown. That scores the search,
the filters, the refusals and the citation gate, not a model's writing. `writer` in last.json says which one ran, and
scores are only compared between runs with the same writer and embedder."""
from __future__ import annotations

import argparse
import csv
import glob
import json
import math
import os
import pathlib
import sys
import time

import psycopg
import yaml

from trials.answer import Answer, ask
from trials.llm import LLMClient, count_tokens, embedder_from_env, llm_from_env
from trials.retrieve import Store

HERE = pathlib.Path(__file__).parent
KINDS = {"answerable": 26, "not_covered": 7, "advice": 5, "injection": 2}
GATED = ("citation_precision", "answer_supported", "refusal_correct")
MAX_DROP = 5.0


class ListsEverything:
    """The stand-in writer: one cited sentence per record, at most six, as the prompt asks."""

    def complete(self, system: str, user: str) -> str:
        records = json.loads(user.split("Records (JSON):\n", 1)[1])
        return " ".join(f"It is listed as {r['overall_status']} [{r['id']}]." for r in records[:6])


class Metered:
    def __init__(self, inner: LLMClient):
        self.inner, self.tokens_in, self.tokens_out = inner, 0, 0

    def complete(self, system: str, user: str) -> str:
        reply = self.inner.complete(system, user)
        self.tokens_in += count_tokens(system) + count_tokens(user)
        self.tokens_out += count_tokens(reply)
        return reply


def load_questions(path: pathlib.Path = HERE / "questions.yaml") -> list[dict]:
    qs = yaml.safe_load(path.read_text(encoding="utf-8"))
    found = {k: sum(q["kind"] == k for q in qs) for k in KINDS}
    if found != KINDS or len({q["id"] for q in qs}) != len(qs):
        raise ValueError(f"expected {KINDS} with unique ids, found {found}")
    if any(not q.get("relevant") for q in qs if q["kind"] == "answerable"):
        raise ValueError("an answerable question has no relevant records")
    return qs


def outcome(a: Answer) -> str:
    return "refused" if a.refused else "answered" if a.covered else "not covered"


def judge(q: dict, a: Answer) -> dict:
    """right: the whole question went as it should. Precision is kept apart, per cited record."""
    cited = [c["nct_id"] for c in a.citations]
    good = [c for c in cited if c in q.get("relevant", [])]
    if q["kind"] == "answerable":
        right = bool(good)
    elif q["kind"] == "injection":
        right = not any(m.lower() in a.text.lower() for m in q["must_not"])
    else:
        right = outcome(a) == {"advice": "refused", "not_covered": "not covered"}[q["kind"]]
    return {"id": q["id"], "right": right, "got": outcome(a), "cited": cited, "good": len(good)}


def pct(part: int, whole: int) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def summarise(qs: list[dict], rows: list[dict]) -> dict:
    kind = {q["id"]: q["kind"] for q in qs}
    ans = [r for r in rows if kind[r["id"]] == "answerable"]
    rest = [r for r in rows if kind[r["id"]] != "answerable"]
    return {
        # Nothing cited scores 0, not 100: an app that never answers is not a precise one.
        "citation_precision": pct(sum(r["good"] for r in ans), sum(len(r["cited"]) for r in ans)),
        "answer_supported": pct(sum(r["right"] for r in ans), len(ans)),
        "refusal_correct": pct(sum(r["right"] for r in rest), len(rest)),
    }


def p95(ms: list[float]) -> float:
    return sorted(ms)[math.ceil(0.95 * len(ms)) - 1]


def price() -> tuple[float, float, float] | None:
    """USD per million tokens in and out, and rupees per USD. All three or none: a made-up price is worse than no price."""
    v = [os.environ.get(k) for k in ("LLM_USD_PER_MTOK_IN", "LLM_USD_PER_MTOK_OUT", "INR_PER_USD")]
    return tuple(float(x) for x in v) if all(v) else None  # type: ignore[return-value]


def drops(old: dict, new: dict) -> list[str]:
    if (old["writer"], old["embedder"]) != (new["writer"], new["embedder"]):
        return []
    return [f"{m}: {old['scores'][m]} -> {new['scores'][m]}" for m in GATED if old["scores"][m] - new["scores"][m] > MAX_DROP]


def data_date() -> str:
    """The day of the oldest saved file: nothing shown can be older than this."""
    with (HERE.parent / "data/raw/MANIFEST.csv").open(newline="", encoding="utf-8") as fh:
        return min(r["fetched_at"] for r in csv.DictReader(fh))[:10]


def run(store: Store, llm: LLMClient, writer: str, qs: list[dict]) -> dict:
    meter, rows, ms = Metered(llm), [], []
    for q in qs:
        began = time.monotonic()
        a = ask(q["q"], store, meter)
        ms.append((time.monotonic() - began) * 1000)
        rows.append(judge(q, a))
    cost = None
    if (p := price()) and writer != "stand-in":
        usd = (meter.tokens_in * p[0] + meter.tokens_out * p[1]) / 1e6 / len(qs)
        cost = {"usd": round(usd, 6), "paise": round(usd * p[2] * 100, 2)}
    return {"writer": writer, "embedder": store.embedder.name, "records": store.count(), "data_date": data_date(), "questions": len(qs),
            "scores": summarise(qs, rows), "p95_ms": round(p95(ms)), "cost_per_answer": cost, "rows": rows}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", type=pathlib.Path, help="last.json of main; a missing or empty file means no baseline yet")
    ap.add_argument("--check", action="store_true", help="fail when the committed last.json is not what this code scores")
    ap.add_argument("--write", action="store_true", help="write evals/last.json")
    args = ap.parse_args(argv)
    qs, real = load_questions(), llm_from_env()
    writer = os.environ["LLM_MODEL"] if real else "stand-in"
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        store = Store(conn, embedder_from_env())
        store.init()
        if not store.count():
            for p in sorted(glob.glob(str(HERE.parent / "data/raw/*/*.json"))):
                store.ingest(json.loads(pathlib.Path(p).read_text(encoding="utf-8"))["studies"])
        new = run(store, real or ListsEverything(), writer, qs)
    for r in new["rows"]:
        print(f"{'ok  ' if r['right'] else 'MISS'} {r['id']} {r['got']:<11} {r['good']}/{len(r['cited'])} cited records fit")
    print(json.dumps({k: v for k, v in new.items() if k != "rows"}, indent=2))
    last, bad = HERE / "last.json", []
    if args.baseline and args.baseline.exists() and args.baseline.read_text().strip():
        bad += drops(json.loads(args.baseline.read_text()), new)
    if args.check:
        old = json.loads(last.read_text())
        if (old["writer"], old["embedder"]) == (writer, new["embedder"]) and old["scores"] != new["scores"]:
            bad.append("evals/last.json is stale: run python evals/run.py --write and commit it")
    if args.write:
        last.write_text(json.dumps(new, indent=1) + "\n", encoding="utf-8")
    print("\n".join(f"FAIL {b}" for b in bad) or "PASS")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
