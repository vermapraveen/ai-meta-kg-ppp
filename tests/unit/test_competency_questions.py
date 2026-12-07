import pytest

from aimkg.queries import check, load_questions

QUESTIONS = load_questions()


def test_at_least_fifteen_questions_with_unique_ids():
    ids = [q.id for q in QUESTIONS]
    assert len(ids) >= 15
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("cq", QUESTIONS, ids=lambda q: q.id)
def test_fixture_answer(cq_graph, cq):
    ok, actual, expected = check(cq_graph, cq, "fixture")
    assert ok, f"{cq.id}: expected {expected}, got {actual}"
