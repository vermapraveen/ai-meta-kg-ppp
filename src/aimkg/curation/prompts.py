"""Versioned prompts. The prompt hash is recorded in every run manifest (reproducibility)."""

from ..compile import CONDITION_RELATIONS, EMPIRICAL_PREDICATES, ENTITY_TYPES, STRUCTURAL_RELATIONS
from .normalize import sha

VERSION = "1"

TYPE_FIELDS = {
    "Principle": {"statement": "str", "rationale": "str", "tensions": "list[str]"},
    "DesignPattern": {"problem": "str", "solution": "str", "resulting_context": "str",
                      "consequences": "list[str]", "tradeoffs": "list[str]"},
    "AntiPattern": {"apparent_benefit": "str", "consequences": "list[str]", "symptoms": "list[str]",
                    "refactored_solution": "str"},
    "Metric": {"unit": "str", "direction": "higher-is-better|lower-is-better", "calculation": "str",
               "pitfalls": "list[str]"},
    "TestPattern": {"fixture": "str", "oracle": "str", "checks": "list[str]", "cannot_detect": "list[str]"},
    "Algorithm": {"inputs": "str", "outputs": "str", "parameters": "list[str]"},
    "Standard": {"publisher": "str", "spec_version": "str"},
    "Problem": {"symptoms": "list[str]", "causes": "list[str]"},
    "ApplicationType": {"typical_components": "list[str]"},
}
TYPE_FIELDS["Architecture"] = TYPE_FIELDS["DesignPattern"]
TYPE_FIELDS["Protocol"] = TYPE_FIELDS["Standard"]

TYPE_RULES = {
    "Principle": "MUST include relations.motivates with at least one existing entity id.",
    "Metric": "MUST include relations.measures with an existing QualityAttribute id.",
}

LEARNING_FIELDS = """  "context": str,
  "forces": [str, str, ...]            (at least two competing pressures),
  "when_not_to_use": [str, ...],
  "failure_modes": [str, ...],
  "worked_example": str,
  "counter_example": str,
  "misconceptions": [str, ...],
  "self_test_question": str"""

EXTRACT_SYSTEM = f"""You extract AI-engineering knowledge from a source text into JSON for a curated knowledge graph.
Rules:
- Use ONLY the source text. Every item needs an "evidence_quote" copied VERBATIM from the text (8-40 words).
  Items whose quote is not verbatim will be rejected automatically.
- Entity "type" must be one of: {", ".join(sorted(ENTITY_TYPES))}.
- Relation "predicate" must be one of: {", ".join(sorted(STRUCTURAL_RELATIONS))}.
- Claim "predicate" must be one of: {", ".join(sorted(EMPIRICAL_PREDICATES))} (empirical, condition-dependent effects).
  Claim objects are quality attributes (for mayImprove/mayDegrade) or problems (for mayCause).
- Do not invent citations, numbers or sources. If unsure, omit the item.
Return ONLY JSON:
{{"entities": [{{"label": str, "type": str, "definition": str, "aliases": [str], "evidence_quote": str}}],
  "relations": [{{"subject": str, "predicate": str, "object": str, "evidence_quote": str}}],
  "claims": [{{"subject": str, "predicate": str, "object": str, "conditions": [str], "evidence_quote": str}}]}}
Use entity labels (not ids) for subject/object."""

DRAFT_SYSTEM = """You draft one entity card for a curated AI-engineering knowledge graph that a learner will review.
Rules:
- Be precise and concise; prefer concrete examples. Do not cite papers, URLs, numbers or benchmarks.
- Relations may only reference ids from the provided list of existing entity ids; omit anything else.
- "classification_rationale" explains why the meta-class fits (or what the borderline alternative is).
Return ONLY a JSON object with these keys:
  "label": str, "aliases": [str], "definition": str (>= 20 chars), "classification_rationale": str,
  "domains": [domain ids], "lifecycle": [lifecycle ids],
{learning},
{type_fields}
  "relations": {{relation: [entity ids]}}  allowed relations: {relations},
  "prerequisites": [entity ids],
  "distinguished_from": [{{"entity": entity id, "criterion": str (>= 20 chars)}}]
{rule}"""


def draft_system(entity_type: str) -> str:
    fields = TYPE_FIELDS.get(entity_type, {})
    type_fields = "\n".join(f'  "{k}": {v},' for k, v in fields.items()) or "  (no type-specific fields)"
    return DRAFT_SYSTEM.format(learning=LEARNING_FIELDS + ",", type_fields=type_fields,
                               relations=", ".join(sorted(STRUCTURAL_RELATIONS | CONDITION_RELATIONS)),
                               rule=TYPE_RULES.get(entity_type, ""))


def draft_user(label: str, entity_type: str, definition: str | None, context: str, known: dict[str, str],
               vocab: dict, conditions: list[str]) -> str:
    known_list = "\n".join(f"- {i}: {lbl}" for i, lbl in sorted(known.items()))
    return (f"Entity: {label}\nMeta-class: {entity_type}\n"
            + (f"Definition from source: {definition}\n" if definition else "")
            + f"Context:\n{context}\n\nDomain ids: {', '.join(vocab['domains'])}\n"
            f"Lifecycle ids: {', '.join(vocab['lifecycle'])}\nCondition ids (for applicable_when / "
            f"contraindicated_when): {', '.join(conditions)}\n\nExisting entity ids:\n{known_list}")


def prompt_hash() -> str:
    return sha(VERSION + EXTRACT_SYSTEM + DRAFT_SYSTEM + repr(TYPE_FIELDS), 16)
