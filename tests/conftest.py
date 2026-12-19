import json
import os
import pathlib

import psycopg
import pytest

from trials.llm import HashEmbedder
from trials.retrieve import Store

URL = os.environ.get("TEST_DATABASE_URL", "postgresql://trials:trials@localhost:5432/trials_test")


@pytest.fixture(scope="session")
def studies():
    return json.loads((pathlib.Path(__file__).parent / "fixtures" / "studies.json").read_text(encoding="utf-8"))["studies"]


@pytest.fixture()
def store(studies):
    with psycopg.connect(URL, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS chunks, trial_countries, trials, index_meta")
        s = Store(conn, HashEmbedder())
        s.init()
        assert s.ingest(studies) == {"stored": 10, "skipped": []}
        yield s


class FakeLLM:
    """Answers with a fixed text and remembers what it was shown."""

    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def complete(self, system, user):
        self.calls.append((system, user))
        return self.reply(user) if callable(self.reply) else self.reply
