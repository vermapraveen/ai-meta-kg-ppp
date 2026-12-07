"""SHACL validation (pySHACL) of a data graph against shapes/, with the ontology mixed in for class hierarchy."""

from dataclasses import dataclass

from pyshacl import validate as shacl_validate
from rdflib import RDF, Graph

from .graphs import ontology, shapes
from .namespaces import SH


@dataclass(frozen=True)
class Finding:
    severity: str
    focus: str
    path: str | None
    shape: str
    component: str
    message: str

    def __str__(self):
        path = f" [{self.path}]" if self.path else ""
        return f"{self.severity}: {self.focus}{path}: {self.message}"


@dataclass
class Report:
    findings: list[Finding]

    @property
    def violations(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "Violation"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "Warning"]

    @property
    def conforms(self) -> bool:
        return not self.violations


def _short(node) -> str | None:
    if node is None:
        return None
    text = str(node)
    return text.rsplit("#", 1)[-1] if "#" in text else text.replace("https://ai-mkg.example.org/id/", "ent:")


def validate(data: Graph, shapes_graph: Graph | None = None) -> Report:
    _, results, text = shacl_validate(
        data, shacl_graph=shapes_graph or shapes(), ont_graph=ontology(), inference="none",
        allow_warnings=True, abort_on_first=False, meta_shacl=False,
    )
    if not isinstance(results, Graph):
        raise TypeError(f"SHACL engine failure (check shapes/): {text}")
    findings = []
    for r in results.subjects(RDF.type, SH.ValidationResult):
        v = {p: results.value(r, SH[p]) for p in
             ("resultSeverity", "focusNode", "resultPath", "sourceShape", "sourceConstraintComponent", "resultMessage")}
        findings.append(Finding(
            severity=_short(v["resultSeverity"]),
            focus=_short(v["focusNode"]),
            path=_short(v["resultPath"]),
            shape=str(v["sourceShape"]),
            component=_short(v["sourceConstraintComponent"]),
            message=str(v["resultMessage"] or ""),
        ))
    findings.sort(key=lambda f: (f.severity, f.focus, f.path or "", f.message))
    return Report(findings)
