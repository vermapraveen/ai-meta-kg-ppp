"""Deterministic offline stand-ins for the extraction and drafting LLM calls.

Extraction understands a simple authoring convention so offline demos and tests are meaningful:
    - **Label** (MetaClass): definition sentence.
    RELATION: subject | predicate | object
    CLAIM: subject | mayImprove | object | condition; condition
Drafting fills every required field with text prefixed "MOCK" so mock drafts can never be mistaken for real ones.
"""

import json
import re

from ..llm import MockLLM
from .prompts import TYPE_FIELDS

ENTITY_LINE = re.compile(r"^\s*[-*]\s*\*\*(?P<label>[^*]+)\*\*\s*\((?P<type>\w+)\):\s*(?P<definition>.+?)\s*$", re.MULTILINE)
RELATION_LINE = re.compile(r"^RELATION:\s*(?P<body>.+?)\s*$", re.MULTILINE)
CLAIM_LINE = re.compile(r"^CLAIM:\s*(?P<body>.+?)\s*$", re.MULTILINE)


def extract(messages: list[dict]) -> str:
    text = messages[-1]["content"].split("\n\n", 1)[-1]
    entities = [{"label": m["label"].strip(), "type": m["type"], "definition": m["definition"],
                 "aliases": [], "evidence_quote": m["definition"]} for m in ENTITY_LINE.finditer(text)]
    relations, claims = [], []
    for m in RELATION_LINE.finditer(text):
        parts = [p.strip() for p in m["body"].split("|")]
        if len(parts) == 3:
            relations.append({"subject": parts[0], "predicate": parts[1], "object": parts[2],
                              "evidence_quote": m.group(0)})
    for m in CLAIM_LINE.finditer(text):
        parts = [p.strip() for p in m["body"].split("|")]
        if len(parts) >= 3:
            conds = [c.strip() for c in parts[3].split(";")] if len(parts) > 3 and parts[3] != "none" else []
            claims.append({"subject": parts[0], "predicate": parts[1], "object": parts[2], "conditions": conds,
                           "evidence_quote": m.group(0)})
    return json.dumps({"entities": entities, "relations": relations, "claims": claims})


def _field(prompt: str, name: str) -> str:
    m = re.search(rf"^{name}: (.+)$", prompt, re.MULTILINE)
    return m.group(1).strip() if m else ""


def draft(messages: list[dict]) -> str:
    user = messages[-1]["content"]
    label, etype = _field(user, "Entity"), _field(user, "Meta-class")
    known = re.findall(r"^- ([a-z0-9-]+): (.+)$", user, re.MULTILINE)
    domains = [d.strip() for d in _field(user, "Domain ids").split(",") if d.strip()]
    lifecycle = [d.strip() for d in _field(user, "Lifecycle ids").split(",") if d.strip()]
    card = {
        "label": label, "aliases": [],
        "definition": _field(user, "Definition from source") or f"MOCK definition of {label} for offline testing.",
        "classification_rationale": f"MOCK: classified as {etype} by the offline mock drafter.",
        "domains": domains[:1], "lifecycle": lifecycle[:1],
        "context": f"MOCK context for {label}.",
        "forces": ["MOCK force: benefit pressure", "MOCK force: cost pressure"],
        "when_not_to_use": ["MOCK contraindication"], "failure_modes": ["MOCK failure mode"],
        "worked_example": "MOCK worked example.", "counter_example": "MOCK counter-example.",
        "misconceptions": ["MOCK misconception"], "self_test_question": f"MOCK: what is {label}?",
        "relations": {},
    }
    for key, kind in TYPE_FIELDS.get(etype, {}).items():
        if kind.startswith("list"):
            card[key] = [f"MOCK {key}"]
        elif "|" in kind:
            card[key] = kind.split("|")[0]
        else:
            card[key] = f"MOCK {key}"
    if etype == "Principle" and known:
        card["relations"]["motivates"] = [known[0][0]]
    if etype == "Metric":
        qa = next((i for i, lbl in known if "quality" in lbl.lower() or i in {"accuracy", "latency"}), None)
        if qa:
            card["relations"]["measures"] = [qa]
    return json.dumps(card)


def mock_llm() -> MockLLM:
    return MockLLM(responses={"extract": extract, "draft_card": draft}, model="mock-curation")
