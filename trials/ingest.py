"""Import saved API pages: python -m trials.ingest data/raw/**/*.json"""
from __future__ import annotations

import json
import os
import sys

import psycopg

from .llm import embedder_from_env
from .retrieve import Store


def main(paths: list[str]) -> int:
    if not paths:
        print(__doc__)
        return 2
    bad = 0
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        store = Store(conn, embedder_from_env())
        store.init()
        for p in paths:
            with open(p, encoding="utf-8") as fh:
                r = store.ingest(json.load(fh)["studies"])
            bad += len(r["skipped"])
            print(f"{p}: stored {r['stored']}, skipped {len(r['skipped'])} {r['skipped'] or ''}")
        print(f"{store.count()} trials in the database")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
