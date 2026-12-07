"""Phase gate report (spec §4) and learner review queue.

Each check is PASS (automated and satisfied), FAIL (automated and not satisfied) or LEARNER (waiting on a
learner-owned action - the agent cannot and must not satisfy it).
"""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import yaml

from .compile import compile_workspace
from .graphs import with_ontology
from .paths import ADR_DIR, COMPETENCY_FILE, EXPERIMENTS_DIR, INVENTORY_DIR, ROOT, SEED
from .queries import check, load_questions

SEED_MANIFEST = INVENTORY_DIR / "seed-manifest.yaml"
RETROSPECTIVE = ROOT / "docs" / "learning" / "slice-retrospective.md"
SLICE_EXPERIMENT = "slice-retrieval"


@dataclass
class Check:
    phase: int
    name: str
    status: str
    detail: str = ""


def _tracked(path: Path) -> bool:
    out = subprocess.run(["git", "ls-files", path.relative_to(ROOT).as_posix()], cwd=ROOT, capture_output=True,
                         text=True, check=False)
    return bool(out.stdout.strip())


def _adr_statuses() -> dict[str, str]:
    out = {}
    for path in sorted(ADR_DIR.glob("*.md")):
        m = re.search(r"^- Status: (\w+)", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
        out[path.stem] = m.group(1) if m else "Unknown"
    return out


def manifest() -> list[dict]:
    return yaml.safe_load(SEED_MANIFEST.read_text(encoding="utf-8"))["seed"]


def _ok(cond: bool) -> str:
    return "PASS" if cond else "FAIL"


def run_gates() -> list[Check]:
    from .evaluation.experiment import PreregistrationError, check_preregistration, load_config
    from .reasoning import reason
    from .validate import validate

    result = compile_workspace(SEED)
    graph = with_ontology(result.proposed)
    questions = load_questions()
    checks: list[Check] = []

    def add(*args):
        checks.append(Check(*args))

    answered = [q for q in questions if q.raw.get("learner_answer")]
    add(0, "competency questions >= 15", _ok(len(questions) >= 15), f"{len(questions)} questions")
    add(0, "competency questions versioned", _ok(_tracked(COMPETENCY_FILE)), str(COMPETENCY_FILE.relative_to(ROOT)))
    add(0, "learner answers recorded", "PASS" if len(answered) == len(questions) else "LEARNER",
        f"{len(answered)}/{len(questions)}")

    consistency = reason(result.proposed)
    adrs = _adr_statuses()
    accepted = [k for k, v in adrs.items() if v == "Accepted"]
    add(1, "ontology parses and is consistent", _ok(consistency.consistent), f"{consistency.reasoner}, {consistency.profile}")
    add(1, "ADRs accepted by learner", "PASS" if len(accepted) == len(adrs) else "LEARNER",
        f"{len(accepted)}/{len(adrs)} accepted")

    cards = result.entities
    slice_ids = [e["id"] for e in manifest() if e.get("slice")]
    verified = [i for i in slice_ids if (cards.get(i, {}).get("learning") or {}).get("status") == "verified"]
    add(2, "10 slice entities present", _ok(len(slice_ids) == 10 and all(i in cards for i in slice_ids)),
        f"{sum(i in cards for i in slice_ids)}/10")
    add(2, "slice entities verified by learner", "PASS" if len(verified) == len(slice_ids) else "LEARNER",
        f"{len(verified)}/{len(slice_ids)}")
    slice_cqs = [q for q in questions if q.raw.get("slice")]
    slice_ok = [q.id for q in slice_cqs if q.expected("seed") is not None and check(graph, q, "seed")[0]]
    add(2, "slice CQs pass", _ok(len(slice_ok) == len(slice_cqs)), f"{len(slice_ok)}/{len(slice_cqs)}")
    try:
        prereg = check_preregistration(SLICE_EXPERIMENT, load_config(SLICE_EXPERIMENT))
        add(2, "predictions pre-registered", "PASS", f"commit {prereg['commit'][:8]}")
    except PreregistrationError as exc:
        add(2, "predictions pre-registered", "LEARNER", str(exc).splitlines()[1].strip(" -") if "\n" in str(exc) else str(exc))
    real_runs = [p for p in (EXPERIMENTS_DIR / "results" / SLICE_EXPERIMENT).glob("*.json") if p.name != "smoke.json"]
    add(2, "real experiment run recorded", "PASS" if real_runs else "LEARNER", f"{len(real_runs)} run(s)")
    retro = RETROSPECTIVE.read_text(encoding="utf-8") if RETROSPECTIVE.exists() else ""
    add(2, "slice retrospective written", "LEARNER" if "| H1 | | |" in retro or not retro else "PASS",
        str(RETROSPECTIVE.relative_to(ROOT)))

    seed = manifest()
    types_ok = all(cards.get(e["id"], {}).get("type") == e["type"] for e in seed)
    add(3, "40 seed entries present with manifest types",
        _ok(len(seed) == 40 and len({e["id"] for e in seed}) == 40 and types_ok and set(cards) >= {e["id"] for e in seed}),
        f"{len(cards)} curated cards, {len(seed)} seed manifest entries")
    report = validate(result.proposed)
    add(3, "seed graph SHACL-valid", _ok(report.conforms),
        f"{len(report.violations)} violations, {len(report.warnings)} warnings")
    adr4 = (ADR_DIR / "0004-classification-criteria.md").read_text(encoding="utf-8").lower()
    borderline = [e for e in seed if e.get("borderline")]
    missing = [e["id"] for e in borderline if cards[e["id"]]["label"].lower() not in adr4]
    add(3, "borderline classifications documented in ADR 0004", _ok(not missing), ", ".join(missing) or f"{len(borderline)} documented")
    add(3, "proposals separated from approved graph", _ok(len(result.approved) < len(result.proposed)),
        f"approved {len(result.approved)} / proposed {len(result.proposed)} triples")
    seed_cqs = [q for q in questions if q.expected("seed") is not None]
    seed_ok = [q.id for q in seed_cqs if check(graph, q, "seed")[0]]
    add(3, "seed CQs pass", _ok(len(seed_ok) == len(seed_cqs)), f"{len(seed_ok)}/{len(seed_cqs)}")
    approved = [i for i, c in cards.items() if (c.get("review") or {}).get("status") == "approved"]
    seed_ids = {e["id"] for e in seed}
    seed_approved = [i for i in approved if i in seed_ids]
    add(3, "seed entries reviewed by learner", "PASS" if len(seed_approved) == len(seed_ids) else "LEARNER",
        f"{len(seed_approved)}/{len(seed_ids)} approved")
    checks.extend(_later_gates(result, report, consistency))
    return checks


def _later_gates(result, report, consistency) -> list[Check]:
    from .access import materialize
    from .coverage import inventory_coverage
    from .curation.pipeline import list_runs
    from .discovery.engine import Discovery
    from .discovery.index import KnowledgeView
    from .lab.runner import registry
    from .lab.suites import SUITES
    from .llm import llm_status
    from .namespaces import GRAPH, MKG

    out: list[Check] = []
    status = llm_status()
    out.append(Check(4, "LLM gateway configured (.env)", "PASS" if status["configured"] else "LEARNER",
                     "missing: " + ", ".join(status["missing"]) if status["missing"] else str(status["model"])))
    runs = [r for r in list_runs() if not r["rolled_back"]]
    unpromoted = [r["run_id"] for r in runs if not r["promotions"] and r["counts"].get("cards", 0)]
    out.append(Check(4, "staged runs reviewed and promoted", "LEARNER" if unpromoted else "PASS",
                     f"{len(runs)} run(s); awaiting review: {', '.join(unpromoted) or 'none'}"))
    meta = materialize(result.proposed).graph(GRAPH["inferred/meta"])
    out.append(Check(5, "inferred facts carry derivation metadata",
                     "PASS" if any(meta.subjects(MKG.reasoner, None)) else "FAIL", f"{len(meta)} metadata triples"))
    d = Discovery(KnowledgeView.load("proposed", result))
    ok = not d.ask("What are the trade-offs of hybrid search?", "sparql").abstained and \
        d.ask("What is the capital of France?", "sparql").abstained
    out.append(Check(6, "discovery answers known and abstains on unknown", "PASS" if ok else "FAIL", "sparql mode probe"))
    out.append(Check(7, "test registry matches implemented suites",
                     "PASS" if {s["id"] for s in registry()} == set(SUITES) else "FAIL", f"{len(SUITES)} suites"))
    from .evaluation.experiment import PreregistrationError, check_preregistration, load_config
    try:
        check_preregistration("architecture-comparison", load_config("architecture-comparison"))
        out.append(Check(7, "architecture comparison pre-registered", "PASS", ""))
    except PreregistrationError:
        out.append(Check(7, "architecture comparison pre-registered", "LEARNER",
                         "experiments/predictions/architecture-comparison.yaml"))
    n = len(result.entities)
    out.append(Check(8, "curated set expanded to 100-150 entries", "PASS" if n >= 100 else "LEARNER",
                     f"{n} curated (promote reviewed batches: `aimkg expand propose`, `aimkg promote`)"))
    out.append(Check(8, "curated set passes earlier gates", "PASS" if report.conforms and consistency.consistent else "FAIL",
                     f"{len(report.violations)} SHACL violations, consistent={consistency.consistent}"))
    inv = inventory_coverage(result.entities)
    share = inv["dispositioned_share"] or 0
    out.append(Check(9, "100% of inventory mapped or dispositioned", "PASS" if share >= 1 else "LEARNER",
                     f"{share:.1%} ({inv['summary']})"))
    return out


def review_queue() -> str:
    result = compile_workspace(SEED)
    cards = result.entities
    sources = yaml.safe_load(SEED.sources_file.read_text(encoding="utf-8"))["sources"]
    lines = ["# Learner review queue", "", "## Entities (review status / learning status)", "",
             "| # | id | type | review | learning |", "|---|---|---|---|---|"]
    for e in manifest():
        c = cards.get(e["id"], {})
        lines.append(f"| {e['n']} | {e['id']}{' (slice)' if e.get('slice') else ''} | {e['type']} | "
                     f"{(c.get('review') or {}).get('status', 'missing')} | {(c.get('learning') or {}).get('status') or '-'} |")
    lines += ["", "## Assertions", "", "| assertion | subject | predicate | object | review | evidence sources |",
              "|---|---|---|---|---|---|"]
    status = {s["id"]: s.get("status", "lead") for s in sources}
    for cid, c in sorted(cards.items()):
        for a in c.get("assertions") or []:
            ev = ", ".join(f"{e['source']} ({status.get(e['source'], 'unknown')})" for e in a.get("evidence") or []) or "none"
            lines.append(f"| {a['id']} | {cid} | {a['predicate']} | {a['object']} | "
                         f"{(a.get('review') or {}).get('status', 'proposed')} | {ev} |")
    lead = [s["id"] for s in sources if s.get("status", "lead") == "lead"]
    lines += ["", f"## Sources to verify ({len(lead)} leads)", ""] + [f"- {s}" for s in lead]
    lines += ["", "## ADRs", ""] + [f"- {k}: {v}" for k, v in _adr_statuses().items()]
    if result.blocked:
        lines += ["", "## Approved but blocked from the trusted graph", ""] + [f"- {i}: {r}" for i, r in result.blocked]
    return "\n".join(lines) + "\n"
