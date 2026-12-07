"""Competency-question runner: loads questions.yaml, fills {{placeholders}} and executes SPARQL."""

import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from rdflib import Graph

from .namespaces import ENT, sparql_prologue
from .paths import COMPETENCY_FILE, QUERIES_DIR

PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


@dataclass
class CompetencyQuestion:
    id: str
    question: str
    query: str
    compare: list[str]
    raw: dict

    def params(self, context: str) -> dict:
        return (self.raw.get(context) or {}).get("params") or {}

    def expected(self, context: str):
        return (self.raw.get(context) or {}).get("expected")


def load_questions(path: Path = COMPETENCY_FILE) -> list[CompetencyQuestion]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [
        CompetencyQuestion(id=q["id"], question=q["question"], query=q["query"],
                           compare=q.get("compare", ["id"]), raw=q)
        for q in doc["questions"]
    ]


def _iri_list(value) -> str:
    values = value if isinstance(value, list) else [value]
    return " ".join(f"<{ENT[v]}>" for v in values)


def render(query_file: str, params: dict) -> str:
    text = (QUERIES_DIR / query_file).read_text(encoding="utf-8")

    def sub(match):
        name = match.group(1)
        if name not in params:
            raise KeyError(f"{query_file}: missing parameter {name!r}")
        return _iri_list(params[name])

    return sparql_prologue() + PLACEHOLDER.sub(sub, text)


def run(graph: Graph, cq: CompetencyQuestion, context: str) -> list[dict]:
    result = graph.query(render(cq.query, cq.params(context)))
    names = [str(v) for v in result.vars]
    return [{n: (None if row[i] is None else str(row[i])) for i, n in enumerate(names)} for row in result]


def project(rows: list[dict], compare: list[str]) -> list:
    if len(compare) == 1:
        return sorted(r[compare[0]] for r in rows)
    return sorted([r[c] for c in compare] for r in rows)


def check(graph: Graph, cq: CompetencyQuestion, context: str) -> tuple[bool, object, object]:
    """Compare query results against the expected answer recorded for `context` (fixture or seed)."""
    rows = run(graph, cq, context)
    expected = cq.expected(context)
    if isinstance(expected, dict) and "count" in expected:
        return len(rows) == expected["count"], {"count": len(rows)}, expected
    actual = project(rows, cq.compare)
    want = sorted(expected) if expected and not isinstance(expected[0], list) else sorted(expected or [])
    return actual == want, actual, want
