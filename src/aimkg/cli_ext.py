"""CLI commands for phases 4-9 (registered from cli.py)."""

import json
import sys


def _llm(kind: str | None, purpose: str = "curation"):
    if kind == "mock":
        from .curation.mock import mock_llm
        return mock_llm() if purpose == "curation" else None
    from .llm import get_llm
    return get_llm(kind)


# ---------------------------------------------------------------------------- Phase 4
def cmd_llm(args) -> int:
    from .llm import LLMError, LLMNotConfigured, get_llm, llm_status
    status = llm_status()
    print(json.dumps({k: v for k, v in status.items() if k != "endpoint"} | {"endpoint_set": bool(status["endpoint"])}))
    if args.action == "ping":
        try:
            r = get_llm("remote", cache=False).chat([{"role": "user", "content": "Reply with the single word: pong"}],
                                                    name="ping", max_tokens=512)
        except (LLMNotConfigured, LLMError) as exc:
            print(f"ping failed: {exc}", file=sys.stderr)
            return 1
        print(f"model={r.model} latency_ms={r.latency_ms:.0f} reply={r.text!r}")
    return 0 if status["configured"] or args.action == "status" else 1


def cmd_ingest(args) -> int:
    from .curation.pipeline import Pipeline, list_runs, rollback
    if args.action == "list":
        for m in list_runs():
            state = "rolled back" if m["rolled_back"] else f"{len(m['promotions'])} promotion(s)"
            print(f"{m['run_id']}  {m['started_at']}  model={m['config']['model']}  {m['counts']}  {state}")
        return 0
    if args.action == "rollback":
        print(json.dumps(rollback(args.run)))
        return 0
    result = Pipeline(_llm(args.llm), draft=not args.no_draft).run(args.source or None, force=args.force)
    if result.skipped:
        print("no new or changed sources in data/raw/ (use --force to re-run)")
        return 0
    print(f"{result.run_id}: {result.counts}\nreview: {result.staging_dir / 'report.md'}")
    return 0


def cmd_promote(args) -> int:
    from .curation.pipeline import promote
    try:
        done = promote(args.run, by=args.by, ids=args.only or None)
    except PermissionError as exc:
        print(exc, file=sys.stderr)
        return 3
    print(json.dumps(done, indent=1))
    print("Promoted records are still `proposed`; run `aimkg build` and review them.")
    return 0


# ---------------------------------------------------------------------------- Phase 5
def _params(pairs: list[str] | None) -> dict:
    out: dict = {}
    for pair in pairs or []:
        key, _, value = pair.partition("=")
        out[key] = value.split(",") if "," in value else value
    return out


def cmd_query(args) -> int:
    from .access import layer_graph, run_template, templates
    if args.template == "list":
        for t in templates().values():
            print(f"{t.id:22s} params={t.params}  {t.description}")
        return 0
    rows = run_template(layer_graph(args.layer, inferred=args.inferred), args.template, **_params(args.param))
    for r in rows:
        print(json.dumps(r, ensure_ascii=False))
    if not rows:
        print("(no results: not recorded - open world, this is not 'false')")
    return 0


def cmd_materialize(args) -> int:
    from .access import write_inferred
    path = write_inferred(args.layer)
    print(f"wrote {path}")
    return 0


def cmd_ask(args) -> int:
    from rdflib.namespace import RDF

    from .access import applicability, ask, layer_graph
    from .namespaces import ENT, MKG
    graph = layer_graph(args.layer)
    if args.condition:
        print(applicability(graph, args.subject, args.condition))
        return 0
    from .compile import compile_workspace
    from .paths import SEED
    from .reasoning import closure
    r = compile_workspace(SEED)
    cl = closure(r.proposed if args.layer == "proposed" else r.approved)
    pred = RDF.type if args.predicate in ("a", "type") else MKG[args.predicate]
    obj = MKG[args.object] if pred == RDF.type else ENT[args.object]
    print(ask(cl, ENT[args.subject], pred, obj))
    return 0


# ---------------------------------------------------------------------------- Phase 6
def discovery_llm(kind: str | None):
    if kind == "mock":
        from .discovery.mock import mock_discovery_llm
        return mock_discovery_llm()
    from .llm import get_llm
    return get_llm(kind)


def cmd_discover(args) -> int:
    from .discovery.engine import Discovery
    from .discovery.index import KnowledgeView
    llm = None if args.mode == "sparql" else discovery_llm(args.llm)
    ans = Discovery(KnowledgeView.load(args.layer), llm).ask(args.question, args.mode)
    if args.json:
        print(json.dumps(ans.to_dict(), default=str, indent=1))
        return 0
    print(ans.answer)
    print(f"\n-- mode={ans.mode} layer={ans.layer} model={ans.model} abstained={ans.abstained} "
          f"stop={ans.stop_reason} tokens={ans.prompt_tokens + ans.completion_tokens} {ans.latency_ms:.0f}ms")
    for item in ans.items:
        mark = "*" if item.cid in ans.citations else " "
        print(f" {mark} {item.render()[:160]}")
    if ans.invalid_citations:
        print(f"invalid citations: {ans.invalid_citations}")
    return 0


def cmd_discover_compare(args) -> int:
    from .discovery.compare import render_table, run_comparison, summarize
    from .discovery.engine import Discovery
    from .discovery.index import KnowledgeView
    d = Discovery(KnowledgeView.load(args.layer), discovery_llm(args.llm))
    print(render_table(summarize(run_comparison(d, args.modes))))
    if args.llm == "mock":
        print("\n(mock LLM: numbers exercise the pipeline only and are meaningless)")
    return 0


# ---------------------------------------------------------------------------- Phase 7
def cmd_lab(args) -> int:
    from .lab.runner import registry, run_lab
    if args.action == "list":
        for s in registry():
            print(f"{s['id']:30s} {s['type']:13s} oracle={s['oracle']:13s} domains={','.join(s['domains'])}")
        return 0
    doc = run_lab(args.suite or None, args.llm or "mock", repetitions=args.repetitions)
    for s in doc["suites"]:
        print(f"{s['status']:8s} {s['id']}")
    cov = doc["coverage"]
    print(f"domains covered {len(cov['covered'])}/{len(cov['seed_domains'])}; uncovered: {', '.join(cov['uncovered'])}")
    print("report: reports/lab-" + ("smoke-latest" if doc["smoke"] else doc["run_at"]) + ".md")
    return 1 if any(s["status"] == "fail" for s in doc["suites"]) else 0


# ---------------------------------------------------------------------------- Phase 8
def cmd_expand(args) -> int:
    from .curation.expansion import batch_checks, mock_expansion_llm, propose_batch
    if args.action == "check":
        result = batch_checks()
        print(json.dumps(result, indent=1))
        return 0 if result["ok"] else 1
    llm = mock_expansion_llm() if args.llm == "mock" else _llm(args.llm)
    r = propose_batch(llm, count=args.count, sections=args.section or None)
    if r.skipped:
        print("no pending inventory terms in the selected sections")
        return 0
    print(f"{r.run_id}: {r.counts}")
    print(f"review {r.staging_dir / 'report.md'}, then `aimkg promote {r.run_id} --by <you>`")
    return 0


def cmd_merge(args) -> int:
    from .curation.merge import merge
    try:
        print(json.dumps(merge(args.old, args.new, by=args.by, reason=args.reason or "")))
    except PermissionError as exc:
        print(exc, file=sys.stderr)
        return 3
    return 0


def cmd_coverage(args) -> int:
    from .coverage import write_reports
    print(json.dumps(write_reports(), default=str))
    print("wrote reports/coverage.md and reports/coverage.csv")
    return 0


# ---------------------------------------------------------------------------- Phase 9
def cmd_research(args) -> int:
    from . import research
    if args.action == "gaps":
        print(json.dumps(research.write_research_gaps()))
        print("wrote reports/research-gaps.md")
    elif args.action == "inventory":
        info = research.inventory_report()
        print(json.dumps({"summary": info["summary"], "dispositioned_share": info["dispositioned_share"]}))
        print("wrote reports/inventory-coverage.md")
    elif args.action == "comparisons":
        for entry in research.inventory_comparisons():
            print(f"{entry['term']:40s} -> {entry.get('report', 'not both sides in graph: ' + str(entry['ids']))}")
    else:
        if len(args.ids) != 2:
            print("usage: aimkg research compare <id> <id>", file=sys.stderr)
            return 2
        print(research.compare(*args.ids))
    return 0


def cmd_export(args) -> int:
    from .research import export
    print(f"wrote {export(args.format, 'approved' if args.trusted else args.layer)}")
    return 0


def register(sub):
    p = sub.add_parser("research", help="Phase 9: gaps | inventory | comparisons | compare <a> <b>")
    p.add_argument("action", choices=["gaps", "inventory", "comparisons", "compare"])
    p.add_argument("ids", nargs="*")
    p.set_defaults(func=cmd_research)

    p = sub.add_parser("export", help="export the graph (ttl | jsonld | trig | nt | csv)")
    p.add_argument("--format", choices=["ttl", "jsonld", "trig", "nt", "csv"], default="ttl")
    p.add_argument("--layer", choices=["proposed", "approved"], default="proposed")
    p.add_argument("--trusted", action="store_true", help="publish only verified, human-approved records")
    p.set_defaults(func=cmd_export)
    p = sub.add_parser("expand", help="Phase 8: propose an expansion batch | check the curated set")
    p.add_argument("action", choices=["propose", "check"])
    p.add_argument("--count", type=int, default=70, help="inventory terms to triage")
    p.add_argument("--section", action="append", help="inventory section(s), in priority order")
    p.add_argument("--llm", choices=["remote", "mock"], default=None)
    p.set_defaults(func=cmd_expand)

    p = sub.add_parser("merge", help="learner: merge OLD into NEW, keeping OLD resolvable via a redirect")
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--by", required=True)
    p.add_argument("--reason")
    p.set_defaults(func=cmd_merge)

    p = sub.add_parser("coverage", help="coverage matrix + inventory coverage reports")
    p.set_defaults(func=cmd_coverage)
    p = sub.add_parser("lab", help="Phase 7 test lab: list | run")
    p.add_argument("action", choices=["list", "run"])
    p.add_argument("--suite", action="append")
    p.add_argument("--llm", choices=["remote", "mock"], default=None, help="default mock (smoke)")
    p.add_argument("--repetitions", type=int, default=3)
    p.set_defaults(func=cmd_lab)
    p = sub.add_parser("discover", help="ask the graph a question (sparql | retrieval | graph | llm-only | agent)")
    p.add_argument("question")
    p.add_argument("--mode", default="graph", choices=["sparql", "retrieval", "graph", "llm-only", "agent"])
    p.add_argument("--layer", choices=["proposed", "approved"], default="proposed")
    p.add_argument("--llm", choices=["remote", "mock"], default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_discover)

    p = sub.add_parser("discover-compare", help="compare discovery modes on the golden question set")
    p.add_argument("--modes", nargs="+", default=["sparql", "retrieval", "graph", "agent"])
    p.add_argument("--layer", choices=["proposed", "approved"], default="proposed")
    p.add_argument("--llm", choices=["remote", "mock"], default=None)
    p.set_defaults(func=cmd_discover_compare)
    p = sub.add_parser("query", help="run a query template (`aimkg query list`)")
    p.add_argument("template")
    p.add_argument("--param", action="append", help="name=value (comma-separate lists)")
    p.add_argument("--layer", choices=["proposed", "approved"], default="proposed")
    p.add_argument("--inferred", action="store_true", help="include materialized inferences")
    p.set_defaults(func=cmd_query)

    p = sub.add_parser("materialize", help="write data/inferred/<layer>.trig (named graphs + derivation metadata)")
    p.add_argument("--layer", choices=["proposed", "approved"], default="proposed")
    p.set_defaults(func=cmd_materialize)

    p = sub.add_parser("ask", help="three-valued question: true / false / unknown")
    p.add_argument("subject")
    p.add_argument("predicate", nargs="?", default="type", help="relation local name or 'type'")
    p.add_argument("object", nargs="?", default="KnowledgeEntity")
    p.add_argument("--condition", help="ask applicability of SUBJECT under condition id")
    p.add_argument("--layer", choices=["proposed", "approved"], default="proposed")
    p.set_defaults(func=cmd_ask)
    p = sub.add_parser("llm", help="LLM Gateway configuration status / connectivity check")
    p.add_argument("action", choices=["status", "ping"])
    p.set_defaults(func=cmd_llm)

    p = sub.add_parser("ingest", help="Phase 4 ingestion: run | list | rollback")
    p.add_argument("action", choices=["run", "list", "rollback"])
    p.add_argument("run", nargs="?", help="run id (rollback)")
    p.add_argument("--source", action="append", help="raw source id under data/raw/ (repeatable)")
    p.add_argument("--force", action="store_true", help="re-run even if sources are unchanged")
    p.add_argument("--llm", choices=["remote", "mock"], default=None, help="default: $AIMKG_LLM or remote")
    p.add_argument("--no-draft", action="store_true", help="extract and resolve only, no card drafting")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("promote", help="learner: promote a staged run into the curated cards (stays proposed)")
    p.add_argument("run")
    p.add_argument("--by", required=True, help="your name (not 'agent')")
    p.add_argument("--only", action="append", help="entity or assertion id to promote (repeatable)")
    p.set_defaults(func=cmd_promote)
