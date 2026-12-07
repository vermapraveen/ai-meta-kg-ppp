"""Controlled expansion batches (spec Phase 8).

Pick pending inventory terms, let the LLM triage each one (new entity / alias of an existing entity / exclusion with a
rationale), draft cards for the new ones, then run the Phase 4 checks (duplicates, SHACL quarantine) and stage the
batch for learner review. Drafts never cite sources (evidence_status: unsupported) so no citation can be invented.
"""

import json
from datetime import date
from pathlib import Path

import yaml

from .. import inventory
from ..compile import ENTITY_TYPES
from ..llm import LLMClient
from . import prompts
from .normalize import normalize_label, parse_json, sha, similar, slug
from .pipeline import DUPLICATE_THRESHOLD, CurationPaths, Pipeline, RunResult, _RunState

DEFAULT_SECTIONS = ["Principles", "Quality", "Anti-patterns", "Retrieval", "Query and ranking", "RAG", "Context", "LLM",
                    "Agents", "Testing", "Metrics", "Resilience", "Governance", "Data and knowledge", "Ingestion",
                    "Observability and lifecycle", "Performance", "Search", "Integration", "Applications",
                    "Semantic technologies", "Feedback", "Scenarios", "Comparisons", "Research", "Foundations",
                    "Storage/tools", "Test tools"]
TRIAGE_BATCH = 25

TRIAGE_SYSTEM = f"""You triage terms from an AI-engineering inventory for a curated knowledge graph.
For EACH term decide:
  "new"     - a distinct concept worth its own entity: give label, meta-class type, a one-sentence definition;
  "alias"   - the same concept as an EXISTING entity (give canonical_id from the provided list);
  "exclude" - too broad, a list heading, not AI engineering, or a combination of several concepts (give rationale).
Meta-class must be one of: {", ".join(sorted(ENTITY_TYPES))}.
Prefer "alias" over creating near-duplicates. Do not cite sources.
Return ONLY JSON: {{"terms": [{{"term": str, "disposition": "new"|"alias"|"exclude", "label": str, "type": str,
"definition": str, "canonical_id": str, "rationale": str}}]}}"""

SECTION_TYPES = {"Principles": "Principle", "Quality": "QualityAttribute", "Metrics": "Metric",
                 "Anti-patterns": "AntiPattern", "Testing": "TestPattern", "Scenarios": "Scenario",
                 "Storage/tools": "Technology", "Test tools": "Technology", "Applications": "ApplicationType"}


def mock_triage(messages: list[dict]) -> str:
    user = messages[-1]["content"]
    known = dict(line[2:].split(": ", 1) for line in user.split("Existing entities:\n", 1)[1].splitlines()
                 if line.startswith("- "))
    out = []
    for line in user.split("Terms:\n", 1)[1].split("\n\nExisting entities:", 1)[0].splitlines():
        section, term = line[2:].split(" :: ", 1)
        best = max(((similar(term, lbl), i) for i, lbl in known.items()), default=(0, None))
        if best[0] >= DUPLICATE_THRESHOLD:
            out.append({"term": term, "disposition": "alias", "canonical_id": best[1], "rationale": "MOCK alias"})
        elif "/" in term:
            out.append({"term": term, "disposition": "exclude", "rationale": "MOCK: combines several concepts"})
        else:
            out.append({"term": term, "disposition": "new", "label": term[:1].upper() + term[1:],
                        "type": SECTION_TYPES.get(section, "Technique"),
                        "definition": f"MOCK definition of {term} for offline testing."})
    return json.dumps({"terms": out})


def select_terms(entities: dict, count: int, sections: list[str] | None = None,
                 dispositions_file: Path = inventory.DISPOSITIONS) -> list[inventory.InventoryItem]:
    sections = sections or DEFAULT_SECTIONS
    pending = [i for i in inventory.build(entities) if i.disposition == "pending"]
    already = set((yaml.safe_load(dispositions_file.read_text(encoding="utf-8")) or {}) if dispositions_file.exists() else {})
    seen, chosen = set(), []
    for section in sections:
        for item in pending:
            key = normalize_label(item.term)
            if item.section != section or key in seen or item.key in already:
                continue
            seen.add(key)
            chosen.append(item)
            if len(chosen) >= count:
                return chosen
    return chosen


def propose_batch(llm: LLMClient, count: int = 70, sections: list[str] | None = None,
                  paths: CurationPaths | None = None, triage_only: bool = False) -> RunResult:
    """Triage `count` pending inventory terms and draft cards for the new ones.

    triage_only: record alias/exclusion dispositions and list new-entity candidates without drafting them
    (cheap way to move Phase 9 inventory coverage forward; candidates stay `pending` until drafted)."""
    paths = paths or CurationPaths()
    pipe = Pipeline(llm, paths)
    existing, vocab, conditions, _ = pipe._context()
    terms = select_terms(existing, count, sections, paths.dispositions)
    if not terms:
        return RunResult("", None, skipped=True)
    config = pipe.config() | {"kind": "expansion", "triage_only": triage_only, "terms": [t.key for t in terms]}
    run_id = "batch-" + sha(json.dumps(config, sort_keys=True), 10)
    st = _RunState(run_id, existing, conditions)
    dispositions: dict[str, dict] = {}
    known_list = "\n".join(f"- {i}: {c.get('label', i)}" for i, c in sorted(existing.items()))
    for start in range(0, len(terms), TRIAGE_BATCH):
        chunk = terms[start:start + TRIAGE_BATCH]
        user = ("Terms:\n" + "\n".join(f"- {t.section} :: {t.term}" for t in chunk)
                + f"\n\nExisting entities:\n{known_list}")
        resp = llm.chat([{"role": "system", "content": TRIAGE_SYSTEM}, {"role": "user", "content": user}],
                        name="triage")
        try:
            # models often echo the input line ("Section :: term"); match on the normalized term only
            decided = {normalize_label(str(d.get("term", "")).split(" :: ")[-1]): d
                       for d in parse_json(resp.text).get("terms", [])}
        except (ValueError, TypeError, AttributeError) as exc:
            st.quarantine.append({"kind": "triage", "reason": str(exc), "terms": [t.key for t in chunk],
                                  "raw": resp.text[:2000]})
            continue
        for t in chunk:
            d = decided.get(normalize_label(t.term))
            if not d:
                st.quarantine.append({"kind": "triage", "term": t.key, "reason": "term missing from LLM output"})
                continue
            if d.get("disposition") == "alias" and d.get("canonical_id") in existing:
                dispositions[t.key] = {"canonical_id": d["canonical_id"], "disposition": "mapped",
                                       "note": f"alias proposed by {run_id}: {d.get('rationale', '')}".strip()}
            elif d.get("disposition") == "exclude":
                dispositions[t.key] = {"disposition": "excluded",
                                       "note": f"proposed by {run_id}: {d.get('rationale', 'no rationale')}"}
            elif d.get("disposition") == "new" and d.get("type") in ENTITY_TYPES and d.get("label"):
                cid = slug(d["label"])
                resolved = st.resolve(d["label"])
                best = max(((similar(d["label"], c.get("label", i)), i) for i, c in existing.items()), default=(0, None))
                if resolved in existing or best[0] >= DUPLICATE_THRESHOLD:
                    target = resolved if resolved in existing else best[1]
                    dispositions[t.key] = {"canonical_id": target, "disposition": "mapped",
                                           "note": f"duplicate of existing entity detected by {run_id}"}
                    continue
                if cid in st.candidates:
                    st.candidates[cid]["aliases"] = sorted(set(st.candidates[cid]["aliases"]) | {t.term})
                else:
                    st.candidates[cid] = {"id": cid, "label": d["label"], "type": d["type"],
                                          "definition": d.get("definition", ""), "aliases": [], "quotes": [],
                                          "sources": [], "flags": [f"inventory term: {t.key}"], "assertions": [],
                                          "context_text": f"Inventory section: {t.section}. Term: {t.term}. There is "
                                                          "no source text: draft from well-established knowledge, "
                                                          "keep claims general, cite nothing."}
                dispositions[t.key] = {"canonical_id": cid, "disposition": "mapped",
                                       "note": f"new entity drafted by {run_id}"}
            else:
                st.quarantine.append({"kind": "triage", "term": t.key, "reason": f"unusable decision {d}"})
    candidates = {cid: {k: c[k] for k in ("label", "type", "definition", "flags")} for cid, c in st.candidates.items()}
    if triage_only:
        dispositions = {k: d for k, d in dispositions.items() if not d.get("note", "").startswith("new entity")}
        st.candidates.clear()
    for cand in list(st.candidates.values()):
        pipe._draft(cand, st, vocab, conditions)
    pipe._validate(st, [])
    for key, d in list(dispositions.items()):
        if d.get("note", "").startswith("new entity") and d["canonical_id"] not in st.cards:
            del dispositions[key]  # drafted card was quarantined; the term stays pending
    staging = pipe._stage(st, [], [], config)
    (staging / "dispositions.yaml").write_text(
        yaml.safe_dump({"dispositions": dispositions}, sort_keys=True, allow_unicode=True, width=110),
        encoding="utf-8", newline="\n")
    manifest_path = paths.runs / f"{run_id}.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    (staging / "candidates.yaml").write_text(yaml.safe_dump({"candidates": candidates}, sort_keys=True, width=110),
                                             encoding="utf-8", newline="\n")
    manifest["files"] += ["dispositions.yaml", "candidates.yaml"]
    manifest["counts"]["dispositions"] = len(dispositions)
    manifest["batch"] = {"terms": len(terms), "date": date.today().isoformat()}
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8", newline="\n")
    counts = st.counts() | {"dispositions": len(dispositions), "terms": len(terms)}
    return RunResult(run_id, staging, counts=counts)


def mock_expansion_llm():
    from .mock import mock_llm
    llm = mock_llm()
    llm.responses["triage"] = mock_triage
    return llm


__all__ = ["DEFAULT_SECTIONS", "mock_expansion_llm", "prompts", "propose_batch", "select_terms"]


def batch_checks(ws=None) -> dict:
    """Earlier gates re-run on the curated set after a batch: SHACL, consistency, seed CQ regression, duplicates."""
    from ..compile import compile_workspace
    from ..graphs import with_ontology
    from ..paths import SEED
    from ..queries import check, load_questions
    from ..reasoning import reason
    from ..validate import validate
    ws = ws or SEED
    result = compile_workspace(ws)
    report = validate(result.proposed)
    consistency = reason(result.proposed)
    graph = with_ontology(result.proposed)
    cq_fail = [q.id for q in load_questions() if q.expected("seed") is not None and not check(graph, q, "seed")[0]]
    names: dict[str, list[str]] = {}
    for eid, c in result.entities.items():
        for n in {normalize_label(x) for x in [c.get("label", ""), *(c.get("aliases") or [])] if x}:
            names.setdefault(n, []).append(eid)
    duplicates = {n: ids for n, ids in names.items() if len(set(ids)) > 1}
    return {"entities": len(result.entities), "shacl_violations": len(report.violations),
            "consistent": consistency.consistent, "cq_regressions": cq_fail, "duplicate_labels": duplicates,
            "ok": report.conforms and consistency.consistent and not cq_fail and not duplicates}
