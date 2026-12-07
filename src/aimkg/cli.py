"""aimkg command-line interface."""

import argparse
import json
import sys

from rdflib.compare import isomorphic

from . import inventory
from .compile import CompileError, compile_workspace
from .graphs import with_ontology
from .namespaces import bind_prefixes
from .paths import SEED
from .queries import check, load_questions, run


def _write_graph(graph, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    bind_prefixes(graph).serialize(path, format="longturtle", encoding="utf-8")


def cmd_build(args) -> int:
    result = compile_workspace(SEED)
    targets = [(result.proposed, SEED.proposed_out), (result.approved, SEED.approved_out)]
    if args.check:
        from rdflib import Graph
        stale = [str(p) for g, p in targets if not p.exists() or not isomorphic(g, Graph().parse(p))]
        inv_stale = not inventory.MANIFEST.exists() or inventory.MANIFEST.read_text(encoding="utf-8") != \
            inventory.to_csv(inventory.build(result.entities))
        if inv_stale:
            stale.append(str(inventory.MANIFEST))
        for p in stale:
            print(f"stale: {p} (run `aimkg build`)")
        return 1 if stale else 0
    for g, p in targets:
        _write_graph(g, p)
        print(f"wrote {p} ({len(g)} triples)")
    items = inventory.build(result.entities)
    inventory.MANIFEST.write_text(inventory.to_csv(items), encoding="utf-8", newline="\n")
    print(f"wrote {inventory.MANIFEST} {inventory.summary(items)}")
    for item, reason in result.blocked:
        print(f"blocked from approved graph: {item}: {reason}")
    return 0


def cmd_cq(args) -> int:
    result = compile_workspace(SEED)
    graph = with_ontology(result.proposed if args.layer == "proposed" else result.approved)
    failures = 0
    for cq in load_questions():
        if args.id and cq.id not in args.id:
            continue
        if args.check:
            if cq.expected("seed") is None:
                print(f"{cq.id}: no seed expectation recorded")
                continue
            ok, actual, expected = check(graph, cq, "seed")
            failures += not ok
            print(f"{cq.id}: {'PASS' if ok else 'FAIL'}" + ("" if ok else f" expected={expected} actual={actual}"))
            continue
        try:
            rows = run(graph, cq, "seed")
        except KeyError as exc:
            print(f"{cq.id}: skipped ({exc})")
            continue
        print(f"\n## {cq.id}: {cq.question}")
        if cq.raw.get("learner_answer") is None:
            print("   (no learner answer recorded yet - write yours in competency/questions.yaml first)")
        for row in rows:
            print("   " + json.dumps(row, ensure_ascii=False))
        if not rows:
            print("   (no results - in an open world this means 'not recorded', not 'false')")
    return 1 if failures else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="aimkg")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("build", help="compile seed cards into data/{proposed,approved} and the inventory manifest")
    p.add_argument("--check", action="store_true", help="fail if committed outputs are stale")
    p.set_defaults(func=cmd_build)
    p = sub.add_parser("cq", help="run competency questions against the seed graph")
    p.add_argument("id", nargs="*", help="CQ ids (default: all)")
    p.add_argument("--layer", choices=["proposed", "approved"], default="proposed")
    p.add_argument("--check", action="store_true", help="compare against recorded seed expectations")
    p.set_defaults(func=cmd_cq)
    _register_later_commands(sub)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except CompileError as exc:
        print(f"compile error: {exc}", file=sys.stderr)
        return 2


def cmd_validate(args) -> int:
    from .validate import validate
    result = compile_workspace(SEED)
    report = validate(result.proposed if args.layer == "proposed" else result.approved)
    for f in report.violations + (report.warnings if args.warnings else []):
        print(f)
    print(f"{args.layer}: {len(report.violations)} violations, {len(report.warnings)} warnings"
          + ("" if args.warnings else " (use --warnings to list)"))
    return 0 if report.conforms else 1


def cmd_reason(args) -> int:
    from .reasoning import reason
    result = compile_workspace(SEED)
    r = reason(result.proposed if args.layer == "proposed" else result.approved)
    print(f"{args.layer}: profile={r.profile} reasoner={r.reasoner} closure={len(r.closure)} triples")
    for msg in r.inconsistencies:
        print(f"inconsistent: {msg}")
    print("consistent" if r.consistent else f"{len(r.inconsistencies)} inconsistencies")
    return 0 if r.consistent else 1


def cmd_experiment(args) -> int:
    from .evaluation.experiment import PreregistrationError, run_experiment
    try:
        from .evaluation.experiment import load_config
        if load_config(args.id).get("kind") == "discovery-comparison":
            from .lab.runner import run_architecture_comparison
            path = run_architecture_comparison(args.id, smoke=args.smoke)
            result = json.loads(path.read_text(encoding="utf-8"))
            if result["warning"]:
                print(result["warning"])
            for arm, s in result["summary"].items():
                print(f"{arm:20s} " + "  ".join(f"{k}={v:.3f}" for k, v in s.items() if isinstance(v, float)))
            print(f"wrote {path}")
            return 0
        path = run_experiment(args.id, smoke=args.smoke)
    except PreregistrationError as exc:
        print(exc, file=sys.stderr)
        print("A real run needs your committed predictions first (spec Phase 7: predict, then measure).", file=sys.stderr)
        return 3
    result = json.loads(path.read_text(encoding="utf-8"))
    if result["warning"]:
        print(result["warning"])
    for name, s in result["summary"].items():
        print(f"{name:14s} " + "  ".join(f"{k}={v:.3f}" for k, v in s.items() if v is not None))
    print(f"wrote {path}")
    return 0


def cmd_gates(args) -> int:
    from .gates import run_gates
    checks = run_gates()
    for c in checks:
        print(f"Phase {c.phase}  {c.status:7s}  {c.name}  ({c.detail})")
    counts = {s: sum(c.status == s for c in checks) for s in ("PASS", "FAIL", "LEARNER")}
    print(f"\n{counts['PASS']} pass, {counts['FAIL']} fail, {counts['LEARNER']} waiting on the learner")
    return 1 if counts["FAIL"] else 0


def cmd_review(args) -> int:
    from .gates import review_queue
    text = review_queue()
    if args.write:
        from .paths import REPORTS_DIR
        out = REPORTS_DIR / "review-queue.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {out}")
    else:
        print(text)
    return 0


def _register_later_commands(sub):
    from . import cli_ext
    cli_ext.register(sub)
    p = sub.add_parser("gates", help="report phase gates (PASS / FAIL / LEARNER)")
    p.set_defaults(func=cmd_gates)
    p = sub.add_parser("review", help="learner review queue: entities, assertions, sources, ADRs")
    p.add_argument("--write", action="store_true", help="write reports/review-queue.md")
    p.set_defaults(func=cmd_review)
    p = sub.add_parser("experiment", help="run a pre-registered experiment")
    p.add_argument("action", choices=["run"])
    p.add_argument("id")
    p.add_argument("--smoke", action="store_true", help="synthetic corpus, model-free components; no predictions needed")
    p.set_defaults(func=cmd_experiment)
    p = sub.add_parser("validate", help="SHACL-validate the seed graph")
    p.add_argument("--layer", choices=["proposed", "approved"], default="proposed")
    p.add_argument("--warnings", action="store_true")
    p.set_defaults(func=cmd_validate)
    p = sub.add_parser("reason", help="OWL 2 RL closure + consistency check of the seed graph")
    p.add_argument("--layer", choices=["proposed", "approved"], default="proposed")
    p.set_defaults(func=cmd_reason)


if __name__ == "__main__":
    sys.exit(main())
