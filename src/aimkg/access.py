"""Graph access (spec Phase 5): query templates, materialized inference with derivation metadata, and
three-valued answers that keep 'unknown' distinct from 'false' under the open-world assumption."""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import yaml
from rdflib import BNode, Dataset, Graph, Literal, URIRef
from rdflib.namespace import OWL, PROV, RDF, RDFS, XSD

from .compile import CompileResult, compile_workspace
from .graphs import with_ontology
from .namespaces import ENT, GRAPH, MKG, bind_prefixes, sparql_prologue
from .paths import QUERIES_DIR, ROOT, SEED
from .queries import render
from .reasoning import PROFILE, REASONER, reason

TEMPLATES_FILE = QUERIES_DIR / "templates.yaml"
RULES_DIR = QUERIES_DIR / "rules"
INFERRED_DIR = ROOT / "data" / "inferred"
NOISE_OBJECTS = {OWL.Thing, RDFS.Resource, OWL.NamedIndividual}


@dataclass
class Template:
    id: str
    query: str
    params: list[str]
    description: str


def templates() -> dict[str, Template]:
    doc = yaml.safe_load(TEMPLATES_FILE.read_text(encoding="utf-8"))
    return {t["id"]: Template(t["id"], t["query"], t.get("params", []), t["description"]) for t in doc["templates"]}


def run_template(graph: Graph, template_id: str, **params) -> list[dict]:
    t = templates()[template_id]
    missing = [p for p in t.params if p not in params]
    if missing:
        raise KeyError(f"template {template_id} needs parameters {missing}")
    result = graph.query(render(t.query, params))
    names = [str(v) for v in result.vars]
    return [{n: (None if row[i] is None else str(row[i])) for i, n in enumerate(names)} for row in result]


def layer_graph(layer: str = "proposed", result: CompileResult | None = None, inferred: bool = False) -> Graph:
    result = result or compile_workspace(SEED)
    data = result.proposed if layer == "proposed" else result.approved
    if not inferred:
        return with_ontology(data)
    merged = with_ontology(data)
    for g in materialize(data, layer).graphs():
        if g.identifier != GRAPH["inferred/meta"]:
            for t in g:
                merged.add(t)
    return merged


# ------------------------------------------------------------------------------------------ materialization

def _hash(graph: Graph) -> str:
    lines = sorted(f"{s.n3()} {p.n3()} {o.n3()}" for s, p, o in graph if not isinstance(s, BNode) and not isinstance(o, BNode))
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def materialize(data: Graph, layer: str = "proposed") -> Dataset:
    """Return a Dataset with one named graph per rule plus a metadata graph describing each inference run.

    Graphs: inferred/owl-rl (new triples from the OWL 2 RL closure about entities), inferred/rule/<name> (SPARQL
    rules in queries/rules/), inferred/meta (rule, reasoner, profile, input hash, time, and per-triple
    derivations for SPARQL rules)."""
    ds = Dataset()
    bind_prefixes(ds)
    base = with_ontology(data)
    input_hash = _hash(data)
    now = Literal(datetime.now(UTC).isoformat(timespec="seconds"), datatype=XSD.dateTime)
    meta = ds.graph(GRAPH["inferred/meta"])

    def describe(gid: URIRef, rule: str, count: int):
        meta.add((gid, RDF.type, MKG.InferenceRun))
        meta.add((gid, MKG.rule, Literal(rule)))
        meta.add((gid, MKG.reasoner, Literal(REASONER if rule == "owl2rl-closure" else "rdflib SPARQL CONSTRUCT")))
        meta.add((gid, MKG.profile, Literal(PROFILE)))
        meta.add((gid, MKG.layer, Literal(layer)))
        meta.add((gid, MKG.inputHash, Literal(input_hash)))
        meta.add((gid, MKG.tripleCount, Literal(count)))
        meta.add((gid, PROV.generatedAtTime, now))

    closure = reason(data).closure
    owl_graph = ds.graph(GRAPH["inferred/owl-rl"])
    for s, p, o in closure:
        if (s, p, o) in base or not str(s).startswith(str(ENT)) or o in NOISE_OBJECTS:
            continue
        if p == OWL.sameAs and s == o:
            continue
        owl_graph.add((s, p, o))
    describe(GRAPH["inferred/owl-rl"], "owl2rl-closure", len(owl_graph))

    for rule_file in sorted(RULES_DIR.glob("*.rq")):
        rule = rule_file.stem
        gid = GRAPH[f"inferred/rule/{rule}"]
        g = ds.graph(gid)
        for t in base.query(sparql_prologue() + rule_file.read_text(encoding="utf-8")):
            if t in base:
                continue
            g.add(t)
            d = BNode()
            meta.add((d, RDF.type, MKG.Derivation))
            meta.add((d, RDF.subject, t[0]))
            meta.add((d, RDF.predicate, t[1]))
            meta.add((d, RDF.object, t[2]))
            meta.add((d, MKG.rule, Literal(rule)))
            meta.add((d, PROV.wasGeneratedBy, gid))
        describe(gid, rule, len(g))
    return ds


def write_inferred(layer: str = "proposed", out_dir: Path = INFERRED_DIR) -> Path:
    result = compile_workspace(SEED)
    ds = materialize(result.proposed if layer == "proposed" else result.approved, layer)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{layer}.trig"
    ds.serialize(path, format="trig", encoding="utf-8")
    return path


# ------------------------------------------------------------------------------------------ three-valued answers

TRUE, FALSE, UNKNOWN = "true", "false", "unknown"


def ask(closure: Graph, s: URIRef, p: URIRef, o) -> tuple[str, str]:
    """'true' if asserted or entailed; 'false' only if the negation is entailed (disjoint type or an explicit
    owl:NegativePropertyAssertion); otherwise 'unknown'. Returns (answer, explanation)."""
    if (s, p, o) in closure:
        return TRUE, "asserted or entailed"
    if p == RDF.type:
        for cls in closure.objects(s, RDF.type):
            if (cls, OWL.disjointWith, o) in closure or (o, OWL.disjointWith, cls) in closure:
                return FALSE, f"{s} is a {cls}, which is disjoint with {o}"
        for adc in closure.subjects(RDF.type, OWL.AllDisjointClasses):
            members = set(closure.items(closure.value(adc, OWL.members)))
            mine = members & set(closure.objects(s, RDF.type))
            if o in members and mine - {o}:
                return FALSE, f"{s} is a {next(iter(mine - {o}))}, declared disjoint with {o}"
    for npa in closure.subjects(RDF.type, OWL.NegativePropertyAssertion):
        if (closure.value(npa, OWL.sourceIndividual), closure.value(npa, OWL.assertionProperty),
                closure.value(npa, OWL.targetIndividual)) == (s, p, o):
            return FALSE, "explicit negative property assertion"
    return UNKNOWN, "not stated and not entailed (open world: absence is not falsity)"


def applicability(graph: Graph, entity_id: str, condition_id: str) -> tuple[str, str]:
    e, c = ENT[entity_id], ENT[f"condition/{condition_id}"]
    if (e, MKG.contraindicatedWhen, c) in graph:
        return "contraindicated", "recorded contraindication"
    if (e, MKG.applicableWhen, c) in graph:
        return "applicable", "recorded applicability"
    return UNKNOWN, "no applicability or contraindication recorded"
