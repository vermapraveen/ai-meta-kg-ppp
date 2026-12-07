"""Compile authored YAML (cards, sources, conditions, vocabulary) into proposed and approved RDF graphs.

Structural problems (bad IDs, unknown keys, duplicates, agent self-approval) raise CompileError.
Semantic problems (dangling references, missing fields) are left for SHACL to report.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import DCTERMS, OWL, PROV, RDF, RDFS, SKOS, XSD

from .namespaces import ENT, MKG, bind_prefixes
from .paths import Workspace

ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

ENTITY_TYPES = {
    "Concept", "Principle", "Practice", "DesignPattern", "AntiPattern", "Algorithm", "Technique",
    "Technology", "Standard", "Protocol", "Architecture", "ApplicationType", "Problem", "Scenario",
    "QualityAttribute", "Constraint", "Tradeoff", "Metric", "TestPattern", "TestOracle", "Dataset",
    "Benchmark",
}
SOURCE_TYPES = {"ResearchPaper", "Book", "SpecificationDocument", "Documentation"}
LITERAL_FIELDS = {
    "classification_rationale", "context", "worked_example", "counter_example", "self_test_question",
    "statement", "rationale", "problem", "solution", "resulting_context", "apparent_benefit",
    "refactored_solution", "unit", "direction", "calculation", "fixture", "oracle", "inputs", "outputs",
    "publisher", "spec_version",
}
LIST_LITERAL_FIELDS = {
    "forces", "when_not_to_use", "failure_modes", "misconceptions", "consequences", "tradeoffs",
    "symptoms", "causes", "pitfalls", "checks", "cannot_detect", "parameters", "tensions", "known_uses",
    "typical_components",
}
STRUCTURAL_RELATIONS = {
    "implements", "specializes", "variant_of", "complements", "conflicts_with", "alternative_to",
    "requires", "depends_on", "addresses", "motivates", "conforms_to", "validated_by", "compared_with",
    "measures",
}
CONDITION_RELATIONS = {"applicable_when", "contraindicated_when"}
EMPIRICAL_PREDICATES = {"mayImprove", "mayDegrade", "mayCause"}
REVIEW_STATUSES = {"proposed", "approved", "rejected", "needs-revision"}
STANCES = {"supports", "contradicts"}
AGENT_NAMES = {"agent"}
CARD_META_KEYS = {
    "id", "type", "label", "aliases", "definition", "domains", "lifecycle", "sources", "prerequisites",
    "relations", "distinguished_from", "assertions", "evidence_status", "implementation_maturity",
    "learning", "review", "drafted_by", "created", "version", "provenance",
}
ASSERTION_KEYS = {
    "id", "predicate", "object", "metric", "conditions", "evidence", "rationale", "confidence",
    "drafted_by", "created", "review",
}
TRUSTED_NAMESPACES = (str(MKG), str(RDF), str(RDFS), str(OWL), str(SKOS), str(PROV), str(XSD))


class CompileError(ValueError):
    pass


def camel(key: str) -> str:
    head, *rest = key.split("_")
    return head + "".join(p[:1].upper() + p[1:] for p in rest)


def entity_iri(entity_id: str) -> URIRef:
    return ENT[entity_id]


def kind_iri(kind: str, item_id: str) -> URIRef:
    return ENT[f"{kind}/{item_id}"]


def agent_iri(name: str) -> URIRef:
    return kind_iri("agent", re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"))


@dataclass
class CompileResult:
    proposed: Graph
    approved: Graph
    entities: dict[str, dict] = field(default_factory=dict)
    blocked: list[tuple[str, str]] = field(default_factory=list)


def _load_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def load_cards(cards_dir: Path) -> list[tuple[Path, dict]]:
    cards = []
    for path in sorted(cards_dir.rglob("*.yaml")):
        doc = _load_yaml(path)
        for card in doc.get("cards", [doc] if "id" in doc else []):
            cards.append((path, card))
    return cards


def _check_id(value, where: str) -> str:
    if not isinstance(value, str) or not ID_RE.match(value):
        raise CompileError(f"{where}: invalid id {value!r} (expected kebab-case)")
    return value


def _as_list(value) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _date(value) -> Literal:
    if isinstance(value, date):
        return Literal(value.isoformat(), datatype=XSD.date)
    return Literal(str(value), datatype=XSD.date)


REDIRECTS_FILE = "redirects.yaml"


def load_redirects(ws: Workspace) -> dict[str, dict]:
    return (_load_yaml(ws.cards_dir.parent / REDIRECTS_FILE).get("redirects") or {})


class _Compiler:
    def __init__(self, ws: Workspace):
        self.ws = ws
        self.redirects = load_redirects(ws)
        self.g = bind_prefixes(Graph())
        self.ids: set[str] = set()
        self.entity_status: dict[URIRef, str] = {}
        self.source_status: dict[URIRef, str] = {}
        self.assertions: dict[URIRef, dict] = {}
        self.distinctions: dict[URIRef, tuple[URIRef, URIRef, URIRef]] = {}
        self.always_trusted: set[URIRef] = set()
        self.entities: dict[str, dict] = {}

    def add(self, s, p, o):
        self.g.add((s, p, o))

    def resolve(self, entity_id: str) -> str:
        seen = set()
        while entity_id in self.redirects:
            if entity_id in seen:
                raise CompileError(f"redirect cycle at {entity_id!r}")
            seen.add(entity_id)
            entity_id = self.redirects[entity_id]["replaced_by"]
        return entity_id

    def ref(self, entity_id: str) -> URIRef:
        return entity_iri(self.resolve(entity_id))

    def redirect_nodes(self):
        for old, info in self.redirects.items():
            _check_id(old, "redirects")
            node = entity_iri(old)
            self.add(node, MKG.id, Literal(old))
            self.add(node, OWL.deprecated, Literal(True))
            self.add(node, DCTERMS.isReplacedBy, self.ref(old))
            if info.get("reason"):
                self.add(node, SKOS.historyNote, Literal(info["reason"]))
            self.always_trusted.add(node)

    def _unique(self, key: str, where: str):
        if key in self.ids:
            raise CompileError(f"{where}: duplicate id {key!r}")
        self.ids.add(key)

    def _attribution(self, node, drafted_by: str, created, review: dict | None, where: str):
        self.add(node, MKG.draftedBy, Literal(drafted_by))
        agent = agent_iri(drafted_by)
        self.add(node, PROV.wasAttributedTo, agent)
        self.add(agent, RDF.type, PROV.SoftwareAgent if drafted_by in AGENT_NAMES else PROV.Person)
        self.add(agent, RDFS.label, Literal(drafted_by))
        self.always_trusted.add(agent)
        if created is not None:
            self.add(node, DCTERMS.created, _date(created))
        review = review or {"status": "proposed"}
        status = review.get("status", "proposed")
        if status not in REVIEW_STATUSES:
            raise CompileError(f"{where}: unknown review status {status!r}")
        if status == "approved":
            reviewer = review.get("reviewer")
            if not reviewer or reviewer in AGENT_NAMES:
                raise CompileError(f"{where}: approval requires a human reviewer, not {reviewer!r}")
        self.add(node, MKG.reviewStatus, Literal(status))
        if review.get("reviewer"):
            self.add(node, MKG.reviewedBy, Literal(review["reviewer"]))
        if review.get("date"):
            self.add(node, MKG.reviewDate, _date(review["date"]))
        if review.get("notes"):
            self.add(node, MKG.reviewNotes, Literal(review["notes"]))
        return status

    def vocabulary(self):
        doc = _load_yaml(self.ws.vocabulary_file)
        for kind, cls, scheme in (("domain", MKG.EngineeringDomain, "domains"),
                                  ("lifecycle", MKG.LifecycleStage, "lifecycle")):
            scheme_iri = kind_iri("scheme", scheme)
            self.add(scheme_iri, RDF.type, SKOS.ConceptScheme)
            self.always_trusted.add(scheme_iri)
            for item in doc.get(scheme, []):
                item_id = _check_id(item.get("id"), f"vocabulary {scheme}")
                node = kind_iri(kind, item_id)
                self.add(node, RDF.type, cls)
                self.add(node, MKG.id, Literal(item_id))
                self.add(node, SKOS.prefLabel, Literal(item["label"]))
                if item.get("description"):
                    self.add(node, SKOS.definition, Literal(item["description"]))
                self.add(node, SKOS.inScheme, scheme_iri)
                self.always_trusted.add(node)

    def conditions(self):
        for item in _load_yaml(self.ws.conditions_file).get("conditions", []):
            item_id = _check_id(item.get("id"), "conditions")
            node = kind_iri("condition", item_id)
            self.add(node, RDF.type, MKG.ApplicabilityCondition)
            self.add(node, MKG.id, Literal(item_id))
            self.add(node, SKOS.prefLabel, Literal(item["label"]))
            if item.get("description"):
                self.add(node, SKOS.definition, Literal(item["description"]))
            self.always_trusted.add(node)

    def sources(self, extra: list[dict]):
        for item in _load_yaml(self.ws.sources_file).get("sources", []) + extra:
            item_id = _check_id(item.get("id"), "sources")
            where = f"source {item_id}"
            if item.get("type") not in SOURCE_TYPES:
                raise CompileError(f"{where}: type must be one of {sorted(SOURCE_TYPES)}")
            node = kind_iri("source", item_id)
            status = item.get("status", "lead")
            if status not in {"lead", "verified"}:
                raise CompileError(f"{where}: status must be lead or verified")
            if status == "verified" and not all(item.get(k) for k in ("verified_by", "verified_date", "locator")):
                raise CompileError(f"{where}: verified sources need verified_by, verified_date and locator")
            self.add(node, RDF.type, MKG[item["type"]])
            self.add(node, MKG.id, Literal(item_id))
            self.add(node, DCTERMS.title, Literal(item["title"]))
            for author in _as_list(item.get("authors")):
                self.add(node, DCTERMS.creator, Literal(author))
            if item.get("year"):
                self.add(node, DCTERMS.date, Literal(str(item["year"]), datatype=XSD.gYear))
            for key, pred in (("venue", MKG.venue), ("locator", MKG.sourceLocator), ("notes", RDFS.comment),
                              ("verified_by", MKG.verifiedBy)):
                if item.get(key):
                    self.add(node, pred, Literal(str(item[key])))
            if item.get("verified_date"):
                self.add(node, MKG.verifiedDate, _date(item["verified_date"]))
            self.add(node, MKG.sourceStatus, Literal(status))
            self.source_status[node] = status

    def card(self, path: Path, card: dict):
        where = f"{path.name}"
        entity_id = _check_id(card.get("id"), where)
        where = f"{path.name}#{entity_id}"
        unknown = set(card) - CARD_META_KEYS - LITERAL_FIELDS - LIST_LITERAL_FIELDS
        if unknown:
            raise CompileError(f"{where}: unknown keys {sorted(unknown)}")
        if card.get("type") not in ENTITY_TYPES:
            raise CompileError(f"{where}: type {card.get('type')!r} is not a knowledge-entity meta-class")
        if entity_id in self.redirects:
            raise CompileError(f"{where}: id is redirected to {self.resolve(entity_id)!r}; edit that card instead")
        self._unique(entity_id, where)
        e = entity_iri(entity_id)
        self.entities[entity_id] = card
        self.add(e, RDF.type, MKG[card["type"]])
        self.add(e, MKG.id, Literal(entity_id))
        if card.get("label"):
            self.add(e, SKOS.prefLabel, Literal(card["label"], lang="en"))
        for alias in _as_list(card.get("aliases")):
            self.add(e, SKOS.altLabel, Literal(alias, lang="en"))
        if card.get("definition"):
            self.add(e, SKOS.definition, Literal(card["definition"].strip(), lang="en"))
        for key in LITERAL_FIELDS & set(card):
            self.add(e, MKG[camel(key)], Literal(str(card[key]).strip()))
        for key in LIST_LITERAL_FIELDS & set(card):
            for value in _as_list(card[key]):
                self.add(e, MKG[camel(key)], Literal(str(value).strip()))
        for d in _as_list(card.get("domains")):
            self.add(e, MKG.belongsToDomain, kind_iri("domain", d))
        for stage in _as_list(card.get("lifecycle")):
            self.add(e, MKG.lifecycleStage, kind_iri("lifecycle", stage))
        for src in _as_list(card.get("sources")):
            self.add(e, DCTERMS.source, kind_iri("source", src))
        for pre in _as_list(card.get("prerequisites")):
            self.add(self.ref(pre), MKG.prerequisiteOf, e)
        relations = card.get("relations") or {}
        unknown = set(relations) - STRUCTURAL_RELATIONS - CONDITION_RELATIONS
        if unknown:
            raise CompileError(f"{where}: unknown relations {sorted(unknown)} "
                               f"(empirical claims belong in `assertions`)")
        for rel, targets in relations.items():
            for target in _as_list(targets):
                obj = kind_iri("condition", target) if rel in CONDITION_RELATIONS else self.ref(target)
                self.add(e, MKG[camel(rel)], obj)
        for key, pred in (("evidence_status", MKG.evidenceStatus),
                          ("implementation_maturity", MKG.implementationMaturity)):
            if card.get(key):
                self.add(e, pred, Literal(card[key]))
        learning = card.get("learning") or {}
        if learning.get("status"):
            self.add(e, MKG.learningStatus, Literal(learning["status"]))
        if learning.get("notes"):
            self.add(e, MKG.learningNotes, Literal(learning["notes"].strip()))
        self.add(e, MKG.version, Literal(int(card.get("version", 1))))
        prov = card.get("provenance") or {}
        if prov.get("run"):
            activity = kind_iri("activity", prov["run"])
            self.add(e, PROV.wasGeneratedBy, activity)
            self.add(activity, RDF.type, PROV.Activity)
            self.add(activity, RDFS.label, Literal(prov["run"]))
            self.always_trusted.add(activity)
        drafted_by = card.get("drafted_by", "agent")
        self.entity_status[e] = self._attribution(e, drafted_by, card.get("created"), card.get("review"), where)
        for item in _as_list(card.get("distinguished_from")):
            self.distinction(e, entity_id, item, where)
        for item in _as_list(card.get("assertions")):
            self.assertion(e, item, drafted_by, card.get("created"), where)

    def distinction(self, e: URIRef, entity_id: str, item: dict, where: str):
        other = self.resolve(_check_id(item.get("entity"), f"{where} distinguished_from"))
        a, b = sorted([entity_id, other])
        node = kind_iri("distinction", f"{a}--{b}")
        if node in self.distinctions:
            raise CompileError(f"{where}: distinction {a}/{b} is declared twice; declare it on one card only")
        self.distinctions[node] = (e, entity_iri(a), entity_iri(b))
        self.add(node, RDF.type, MKG.Distinction)
        self.add(node, MKG.between, entity_iri(a))
        self.add(node, MKG.between, entity_iri(b))
        self.add(node, MKG.criterion, Literal(str(item.get("criterion", "")).strip()))
        self.add(node, MKG.declaredBy, e)

    def assertion(self, subject: URIRef, item: dict, drafted_by: str, created, where: str):
        aid = _check_id(item.get("id"), f"{where} assertion")
        where = f"{where} assertion {aid}"
        unknown = set(item) - ASSERTION_KEYS
        if unknown:
            raise CompileError(f"{where}: unknown keys {sorted(unknown)}")
        if item.get("predicate") not in EMPIRICAL_PREDICATES:
            raise CompileError(f"{where}: predicate must be one of {sorted(EMPIRICAL_PREDICATES)}")
        self._unique(f"assertion/{aid}", where)
        node = kind_iri("assertion", aid)
        self.add(node, RDF.type, MKG.Assertion)
        self.add(node, MKG.id, Literal(aid))
        self.add(node, MKG.assertionSubject, subject)
        self.add(node, MKG.assertionPredicate, MKG[item["predicate"]])
        obj = self.ref(item["object"])
        self.add(node, MKG.assertionObject, obj)
        metric = self.ref(item["metric"]) if item.get("metric") else None
        if metric:
            self.add(node, MKG.measuredWith, metric)
        conditions = [kind_iri("condition", c) for c in _as_list(item.get("conditions"))]
        for c in conditions:
            self.add(node, MKG.condition, c)
        for key in ("rationale", "confidence"):
            if item.get(key):
                self.add(node, MKG[key], Literal(str(item[key]).strip()))
        evidence = []
        for n, ev in enumerate(_as_list(item.get("evidence")), start=1):
            stance = ev.get("stance", "supports")
            if stance not in STANCES:
                raise CompileError(f"{where}: evidence stance must be one of {sorted(STANCES)}")
            ev_node = kind_iri("evidence", f"{aid}-{n}")
            source = kind_iri("source", ev["source"])
            self.add(node, MKG.hasEvidence, ev_node)
            self.add(ev_node, RDF.type, MKG.Evidence)
            self.add(ev_node, MKG.evidenceSource, source)
            self.add(ev_node, MKG.stance, Literal(stance))
            if ev.get("locator"):
                self.add(ev_node, MKG.sourceLocator, Literal(str(ev["locator"])))
            if ev.get("note"):
                self.add(ev_node, RDFS.comment, Literal(str(ev["note"]).strip()))
            evidence.append((ev_node, source, stance))
        status = self._attribution(node, item.get("drafted_by", drafted_by), item.get("created", created),
                                   item.get("review"), where)
        self.assertions[node] = {"id": aid, "status": status, "ends": [subject, obj] + ([metric] if metric else []),
                                 "evidence": evidence}

    def approved_graph(self, blocked: list) -> Graph:
        trusted = set(self.always_trusted)
        trusted |= {s for s, st in self.source_status.items() if st == "verified"}
        approved_entities = {e for e, st in self.entity_status.items() if st == "approved"}
        trusted |= approved_entities
        for node, rec in self.assertions.items():
            if rec["status"] != "approved":
                continue
            reasons = []
            if not all(end in approved_entities for end in rec["ends"]):
                reasons.append("subject/object/metric not all approved")
            if not any(stance == "supports" for _, _, stance in rec["evidence"]):
                reasons.append("no supporting evidence")
            if any(self.source_status.get(src) != "verified" for _, src, _ in rec["evidence"]):
                reasons.append("cites an unverified source")
            if reasons:
                blocked.append((f"assertion/{rec['id']}", "; ".join(reasons)))
                continue
            trusted.add(node)
            trusted |= {ev for ev, _, _ in rec["evidence"]}
        for node, (declarer, a, b) in self.distinctions.items():
            if {declarer, a, b} <= approved_entities:
                trusted.add(node)
        out = bind_prefixes(Graph())
        for s, p, o in self.g:
            if s not in trusted:
                continue
            if isinstance(o, Literal) or o in trusted or str(o).startswith(TRUSTED_NAMESPACES):
                out.add((s, p, o))
        return out


def compile_workspace(ws: Workspace, extra_cards: list[tuple[Path, dict]] | None = None,
                      extra_sources: list[dict] | None = None) -> CompileResult:
    """Compile a workspace; `extra_cards`/`extra_sources` let the curation pipeline validate staged candidates
    together with the curated graph without writing them into it."""
    c = _Compiler(ws)
    c.vocabulary()
    c.conditions()
    c.sources(extra_sources or [])
    c.redirect_nodes()
    for path, card in load_cards(ws.cards_dir) + list(extra_cards or []):
        c.card(path, card)
    blocked: list[tuple[str, str]] = []
    approved = c.approved_graph(blocked)
    return CompileResult(proposed=c.g, approved=approved, entities=c.entities, blocked=blocked)
