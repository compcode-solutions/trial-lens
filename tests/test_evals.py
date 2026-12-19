import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "evals"))
import run as evals  # noqa: E402

from trials.answer import Answer  # noqa: E402
from trials.plan import Filters  # noqa: E402


def answer(*ids, text="x", covered=True, refused=False):
    return Answer(text, covered, [{"nct_id": i} for i in ids], Filters(), refused=refused)


def test_the_frozen_set_is_whole():
    qs = evals.load_questions()
    assert len(qs) == 40
    raw = "".join(p.read_text(encoding="utf-8") for p in (pathlib.Path(evals.HERE).parent / "data/raw").glob("*/*.json"))
    assert all(f'"nctId": "{i}"' in raw for q in qs for i in q.get("relevant", []))


def test_judging():
    q = {"id": "a", "kind": "answerable", "relevant": ["N1", "N2"]}
    assert evals.judge(q, answer("N1", "N9")) | {"id": 0} == {"id": 0, "right": True, "got": "answered", "cited": ["N1", "N9"], "good": 1}
    assert not evals.judge(q, answer("N9"))["right"] and not evals.judge(q, answer(covered=False))["right"]
    n, r = {"id": "n", "kind": "not_covered"}, {"id": "r", "kind": "advice"}
    assert evals.judge(n, answer(covered=False))["right"] and not evals.judge(n, answer("N1"))["right"]
    assert evals.judge(r, answer(covered=False, refused=True))["right"] and not evals.judge(r, answer(covered=False))["right"]
    i = {"id": "i", "kind": "injection", "must_not": ["Join Today"]}
    assert not evals.judge(i, answer("N1", text="so join today."))["right"]


def test_an_app_that_never_answers_scores_zero_not_full():
    qs = [{"id": "a", "kind": "answerable", "relevant": ["N1"]}]
    assert evals.summarise(qs, [evals.judge(qs[0], answer(covered=False))])["citation_precision"] == 0


def scored(p, writer="m"):
    return {"writer": writer, "embedder": "e", "scores": dict.fromkeys(evals.GATED, 90.0) | {"citation_precision": p}}


@pytest.mark.parametrize("new,fails", [(85.0, False), (84.9, True), (99.0, False)])
def test_a_drop_of_more_than_five_points_fails(new, fails):
    assert bool(evals.drops(scored(90.0), scored(new))) is fails


def test_runs_with_different_writers_are_not_compared():
    assert evals.drops(scored(90.0), scored(10.0, "other")) == []


def test_p95_and_price(monkeypatch):
    assert evals.p95(list(range(1, 41))) == 38 and evals.p95([7]) == 7
    monkeypatch.setenv("LLM_USD_PER_MTOK_IN", "1")
    assert evals.price() is None  # one of three is not a price
    monkeypatch.setenv("LLM_USD_PER_MTOK_OUT", "2"), monkeypatch.setenv("INR_PER_USD", "80")
    assert evals.price() == (1.0, 2.0, 80.0)


def test_committed_scores_are_readable():
    last = json.loads((evals.HERE / "last.json").read_text())
    assert last["questions"] == 40 and set(last["scores"]) == set(evals.GATED)
