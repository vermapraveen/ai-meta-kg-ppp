"""Coverage matrix (spec Phase 8): domain x type, evidence status, implementation maturity, learning status, test
availability; plus inventory coverage (Phase 9)."""

import csv
import io
from collections import Counter, defaultdict

import yaml

from . import inventory
from .compile import compile_workspace
from .paths import EXPERIMENTS_DIR, REPORTS_DIR, SEED


def _registry_validates() -> set[str]:
    reg = yaml.safe_load((EXPERIMENTS_DIR / "registry.yaml").read_text(encoding="utf-8"))["suites"]
    return {e for s in reg for e in s.get("validates") or []}


def entity_rows(entities: dict | None = None) -> list[dict]:
    entities = entities if entities is not None else compile_workspace(SEED).entities
    runnable = _registry_validates()
    rows = []
    for eid, c in sorted(entities.items()):
        documented = bool((c.get("relations") or {}).get("validated_by")) or c["type"] == "TestPattern"
        rows.append({
            "id": eid, "type": c["type"], "domains": ";".join(c.get("domains") or []),
            "evidence_status": c.get("evidence_status", ""), "implementation_maturity": c.get("implementation_maturity", ""),
            "learning_status": (c.get("learning") or {}).get("status") or "not-started",
            "review_status": (c.get("review") or {}).get("status", "proposed"),
            "test": "runnable" if eid in runnable else ("documented" if documented else "none"),
            "origin": "seed" if not (c.get("provenance") or {}).get("run") else c["provenance"]["run"],
        })
    return rows


def matrix(rows: list[dict]) -> dict:
    by_domain_type: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        for d in r["domains"].split(";") if r["domains"] else ["(none)"]:
            by_domain_type[d][r["type"]] += 1
    count = lambda key: dict(Counter(r[key] for r in rows))
    return {"entities": len(rows), "domain_type": {d: dict(c) for d, c in sorted(by_domain_type.items())},
            "evidence_status": count("evidence_status"), "implementation_maturity": count("implementation_maturity"),
            "learning_status": count("learning_status"), "review_status": count("review_status"),
            "test_availability": count("test"), "types": count("type")}


def inventory_coverage(entities: dict | None = None) -> dict:
    entities = entities if entities is not None else compile_workspace(SEED).entities
    items = inventory.build(entities)
    by_section: dict[str, Counter] = defaultdict(Counter)
    for i in items:
        by_section[i.section][i.disposition] += 1
    summary = inventory.summary(items)
    done = summary.get("mapped", 0) + summary.get("excluded", 0)
    return {"summary": summary, "dispositioned_share": done / summary["total"] if summary["total"] else None,
            "by_section": {s: dict(c) for s, c in by_section.items()}, "items": items}


def render(rows: list[dict], m: dict, inv: dict) -> str:
    types = sorted(m["types"])
    lines = ["# Coverage report", "", f"{m['entities']} curated entities.", "",
             "## Domain x meta-class", "", "| domain | " + " | ".join(types) + " |", "|---" * (len(types) + 1) + "|"]
    for d, c in m["domain_type"].items():
        lines.append(f"| {d} | " + " | ".join(str(c.get(t, "")) for t in types) + " |")
    for key, title in (("evidence_status", "Evidence status"), ("implementation_maturity", "Implementation maturity"),
                       ("learning_status", "Learning status"), ("review_status", "Review status"),
                       ("test_availability", "Test availability (runnable = registered lab suite)")):
        lines += ["", f"## {title}", ""] + [f"- {k}: {v}" for k, v in sorted(m[key].items())]
    gaps = [r["id"] for r in rows if r["test"] == "none"]
    lines += ["", "## Gaps", "", f"- Entities without any test: {len(gaps)}",
              f"- Principles: {m['types'].get('Principle', 0)} (spec Phase 8: add principles proportionally)",
              "", "## Inventory (spec §6)", "",
              f"{inv['summary']} - dispositioned {inv['dispositioned_share']:.1%}", "",
              "| section | mapped | excluded | pending |", "|---|---|---|---|"]
    for s, c in inv["by_section"].items():
        lines.append(f"| {s} | {c.get('mapped', 0)} | {c.get('excluded', 0)} | {c.get('pending', 0)} |")
    return "\n".join(lines) + "\n"


def write_reports() -> dict:
    entities = compile_workspace(SEED).entities
    rows = entity_rows(entities)
    m = matrix(rows)
    inv = inventory_coverage(entities)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "coverage.md").write_text(render(rows, m, inv), encoding="utf-8", newline="\n")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    (REPORTS_DIR / "coverage.csv").write_text(buf.getvalue(), encoding="utf-8", newline="\n")
    return {"entities": m["entities"], "inventory": inv["summary"], "dispositioned_share": inv["dispositioned_share"]}
