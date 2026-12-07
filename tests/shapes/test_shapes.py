import re
from pathlib import Path

import pytest
from rdflib import Graph

from aimkg.compile import compile_workspace
from aimkg.paths import Workspace
from aimkg.validate import validate

FIXTURES = Path(__file__).parents[1] / "fixtures" / "shapes"
NEGATIVE = sorted((FIXTURES / "negative").glob("*.ru"))


@pytest.fixture(scope="module")
def valid_graph() -> Graph:
    return compile_workspace(Workspace.at(FIXTURES / "valid")).proposed


def _copy(g: Graph) -> Graph:
    out = Graph()
    for t in g:
        out.add(t)
    return out


def _expectations(path: Path) -> dict[str, str]:
    return dict(re.findall(r"^# expect-(\w+): (.+)$", path.read_text(encoding="utf-8"), flags=re.MULTILINE))


def test_positive_fixture_conforms(valid_graph):
    report = validate(valid_graph)
    assert report.conforms, "\n".join(map(str, report.violations))


@pytest.mark.parametrize("mutation", NEGATIVE, ids=lambda p: p.stem)
def test_negative_fixture_fails_for_expected_reason(valid_graph, mutation):
    expect = _expectations(mutation)
    g = _copy(valid_graph)
    g.update(mutation.read_text(encoding="utf-8"))
    report = validate(g)
    assert not report.conforms
    focuses = set(expect["focus"].split())
    assert {v.focus for v in report.violations} == focuses, "violations must be confined to the expected focus"
    relevant = [v for v in report.violations if v.focus in focuses]
    if "path" in expect:
        assert any(v.path == expect["path"] for v in relevant), [str(v) for v in relevant]
    if "message" in expect:
        assert any(expect["message"] in v.message for v in relevant), [str(v) for v in relevant]
