from datetime import date

import pytest
from fastapi.testclient import TestClient

from trials.api import create_app
from trials.limits import DailyCap, visitor


@pytest.mark.parametrize("address,who", [
    ("203.0.113.7", "203.0.113.7"),
    (" 203.0.113.7 ", "203.0.113.7"),
    ("::ffff:203.0.113.7", "203.0.113.7"),
    ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
    ("2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),
    ("203.0.113.7, 10.0.0.1", "unknown"), ("", "unknown"), (None, "unknown"),
])
def test_who_counts_as_one_visitor(address, who):
    assert visitor(address) == who


def test_each_visitor_has_a_limit_and_a_new_day_starts_again():
    day = [date(2026, 12, 24)]
    cap = DailyCap(per_visitor=2, today=lambda: day[0])
    assert [cap.take("a") is None for _ in range(3)] == [True, True, False]
    assert cap.take("b") is None
    day[0] = date(2026, 12, 25)
    assert cap.take("a") is None


def test_the_total_holds_whoever_asks_and_a_refusal_is_not_counted():
    cap = DailyCap(per_visitor=1, total=2)
    assert cap.take("a") is None
    assert "1 questions" in cap.take("a")
    assert cap.take("b") is None
    assert "all it may today" in cap.take("c")


def test_zero_means_no_limit():
    cap = DailyCap()
    assert all(cap.take("a") is None for _ in range(50))


def test_the_server_answers_429_with_the_reason_and_never_calls_the_model():
    class Model:
        calls = 0

        def complete(self, system, user):
            Model.calls += 1
            return ""

    app = create_app(database_url="postgresql://nobody@127.0.0.1:1/none", llm=Model(), cap=DailyCap(per_visitor=1))
    cap_full = {"X-Real-IP": "203.0.113.7"}
    client = TestClient(app, raise_server_exceptions=False)  # no startup: no database is needed to be refused
    for path in ("/ask", "/agent"):
        client.post(path, json={"question": "Which trials?"}, headers=cap_full)
        r = client.post(path, json={"question": "Which trials?"}, headers=cap_full)
        assert r.status_code == 429 and "midnight UTC" in r.json()["detail"]
    assert Model.calls == 0
