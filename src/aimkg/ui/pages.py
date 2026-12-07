"""Streamlit pages for the AI-MKG testing and learning UI."""

import json
from datetime import date

import streamlit as st
import yaml

from . import state

TYPE_COLORS = {"Principle": "#f4c542", "QualityAttribute": "#8ecae6", "Metric": "#219ebc", "Problem": "#e76f51",
               "AntiPattern": "#d62828", "DesignPattern": "#90be6d", "Architecture": "#43aa8b", "Technique": "#b5e48c",
               "Algorithm": "#d9ed92", "TestPattern": "#cdb4db", "Standard": "#ffafcc", "Concept": "#e9edc9",
               "Practice": "#ffd6a5", "ApplicationType": "#bde0fe", "Technology": "#adb5bd"}
LLM_KINDS = ["mock", "remote"]


def _llm_choice(key: str) -> str:
    return st.radio("LLM", LLM_KINDS, horizontal=True, key=key,
                    help="mock = deterministic offline stand-in (answers prefixed MOCK); remote = LLM Gateway via .env")


# ------------------------------------------------------------------------------------------------ overview
def overview():
    from ..llm import llm_status
    st.title("AI-MKG - learning and testing workbench")
    st.caption("Everything here is a proposal until you approve it. The agent drafts; you decide.")
    r = state.compiled()
    cards = r.entities
    reviewed = sum((c.get("review") or {}).get("status") == "approved" for c in cards.values())
    learned = sum((c.get("learning") or {}).get("status") == "verified" for c in cards.values())
    claims = sum(len(c.get("assertions") or []) for c in cards.values())
    cols = st.columns(5)
    cols[0].metric("Curated entities", len(cards))
    cols[1].metric("Approved by you", reviewed)
    cols[2].metric("Learned (verified)", learned)
    cols[3].metric("Claims", claims)
    cols[4].metric("Trusted triples", len(r.approved))
    status = llm_status()
    if status["configured"]:
        st.success(f"LLM gateway configured (model {status['model']}).")
    else:
        st.info("LLM gateway not configured - copy .env.example to .env. Mock LLM works offline.")
    if st.button("Run phase gates", type="primary"):
        from ..gates import run_gates
        with st.spinner("Checking gates (SHACL, reasoning, CQs, discovery probe)..."):
            checks = run_gates()
        st.dataframe([{"phase": c.phase, "status": c.status, "check": c.name, "detail": c.detail} for c in checks],
                     use_container_width=True, hide_index=True)
    st.subheader("Your next steps")
    st.markdown("1. **Competency questions** - write your answer before running each query.\n"
                "2. **Review** - accept ADRs, verify sources, approve cards and claims.\n"
                "3. **Lab** - pre-register predictions, commit them, then run experiments.\n"
                "4. **Curation / Expansion** - ingest sources or propose batches, review staged drafts, promote.")


# ------------------------------------------------------------------------------------------------ explorer
def _dot(eid: str, view) -> str:
    cards = view.cards
    lines = ["digraph G {", 'rankdir=LR; node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=10];',
             'edge [fontsize=9, fontname="Helvetica"];']
    nodes = {eid}
    edges = []
    for rel, targets in (cards[eid].get("relations") or {}).items():
        for t in targets if isinstance(targets, list) else [targets]:
            if t in cards:
                edges.append((eid, t, rel))
                nodes.add(t)
    for pre in cards[eid].get("prerequisites") or []:
        if pre in cards:
            edges.append((pre, eid, "prerequisite of"))
            nodes.add(pre)
    for d in cards[eid].get("distinguished_from") or []:
        if d["entity"] in cards:
            edges.append((eid, d["entity"], "distinguished from"))
            nodes.add(d["entity"])
    for a in cards[eid].get("assertions") or []:
        if a["object"] in cards:
            edges.append((eid, a["object"], a["predicate"]))
            nodes.add(a["object"])
    for oid, c in cards.items():
        for rel, targets in (c.get("relations") or {}).items():
            if eid in (targets if isinstance(targets, list) else [targets]):
                edges.append((oid, eid, rel))
                nodes.add(oid)
        if eid in (c.get("prerequisites") or []):
            edges.append((eid, oid, "prerequisite of"))
            nodes.add(oid)
    for n in sorted(nodes):
        c = cards[n]
        color = TYPE_COLORS.get(c["type"], "#ffffff")
        pen = ', penwidth=3' if n == eid else ""
        lines.append(f'"{n}" [label="{c["label"]}\\n({c["type"]})", fillcolor="{color}"{pen}];')
    for s, o, rel in edges:
        style = ', style=dashed, color="#555555"' if rel.startswith("may") else ""
        lines.append(f'"{s}" -> "{o}" [label="{rel}"{style}];')
    return "\n".join(lines + ["}"])


def _card_view(eid: str, view):
    c = view.cards[eid]
    review = (c.get("review") or {}).get("status", "proposed")
    learning = (c.get("learning") or {}).get("status") or "not started"
    st.header(f"{c['label']}  ·  {c['type']}")
    st.caption(f"id `{eid}` · review **{review}** · learning **{learning}** · evidence {c.get('evidence_status')} · "
               f"implementation {c.get('implementation_maturity')}" + (f" · aliases: {', '.join(c['aliases'])}"
                                                                       if c.get("aliases") else ""))
    st.markdown(f"**Definition.** {c.get('definition', '')}")
    with st.expander("Why this meta-class?"):
        st.write(c.get("classification_rationale", "-"))
    tabs = st.tabs(["Learn", "Type-specific", "Claims", "Graph", "Sources"])
    with tabs[0]:
        st.markdown(f"**Context.** {c.get('context', '-')}")
        for key, title in (("forces", "Forces"), ("when_not_to_use", "When NOT to use"), ("failure_modes", "Failure modes"),
                           ("misconceptions", "Misconceptions")):
            st.markdown(f"**{title}**")
            for v in c.get(key) or ["-"]:
                st.markdown(f"- {v}")
        st.markdown(f"**Worked example.** {c.get('worked_example', '-')}")
        st.markdown(f"**Counter-example.** {c.get('counter_example', '-')}")
        for d in c.get("distinguished_from") or []:
            st.markdown(f"**vs {view.label(d['entity'])}:** {d['criterion']}")
        st.info(f"Self-test: {c.get('self_test_question', '-')}")
    with tabs[1]:
        skip = {"id", "type", "label", "aliases", "definition", "classification_rationale", "context", "forces",
                "when_not_to_use", "failure_modes", "misconceptions", "worked_example", "counter_example",
                "self_test_question", "assertions", "distinguished_from", "review", "learning", "sources"}
        st.code(yaml.safe_dump({k: v for k, v in c.items() if k not in skip}, sort_keys=False, allow_unicode=True,
                               width=100), language="yaml")
    with tabs[2]:
        rows = []
        for a in c.get("assertions") or []:
            ev = ", ".join(f"{e['source']} ({view.sources.get(e['source'], {}).get('status', '?')}, {e.get('stance')})"
                           for e in a.get("evidence") or []) or "none"
            rows.append({"id": a["id"], "claim": f"{a['predicate']} {view.label(a['object'])}",
                         "metric": a.get("metric"), "conditions": ", ".join(view.conditions.get(x, x) for x in
                                                                            a.get("conditions") or []),
                         "evidence": ev, "review": (a.get("review") or {}).get("status", "proposed")})
        st.dataframe(rows, use_container_width=True, hide_index=True) if rows else st.write("No claims yet.")
    with tabs[3]:
        st.graphviz_chart(_dot(eid, view), use_container_width=True)
        st.caption("Solid edges: structural relations. Dashed: empirical claims (conditional, possibly unreviewed).")
    with tabs[4]:
        for s in c.get("sources") or []:
            src = view.sources.get(s, {})
            st.markdown(f"- **{src.get('title', s)}** ({', '.join(map(str, src.get('authors') or []))} "
                        f"{src.get('year', '')}) - status `{src.get('status', '?')}`"
                        + (f", locator {src['locator']}" if src.get("locator") else ""))
    _card_actions(eid, c)


def _card_actions(eid: str, c: dict):
    from .. import cards_io
    st.divider()
    st.subheader("Your actions")
    col1, col2 = st.columns(2)
    with col1:
        options = ["read", "classified", "explained", "asserted", "predicted", "verified"]
        cur = (c.get("learning") or {}).get("status")
        status = st.selectbox("Learning status", options, index=options.index(cur) if cur in options else 0,
                              key=f"ls-{eid}")
        notes = st.text_area("Learning notes", (c.get("learning") or {}).get("notes") or "", key=f"ln-{eid}")
        if st.button("Save learning status", key=f"save-ls-{eid}") and (name := state.require_learner()):
            cards_io.set_learning(eid, status, notes or None, learner=name)
            state.refresh()
            st.success("Saved. Run `uv run aimkg build` before committing.")
    with col2:
        decision = st.selectbox("Review decision", ["approved", "needs-revision", "rejected", "proposed"], key=f"rv-{eid}")
        rnotes = st.text_area("Review notes", key=f"rn-{eid}")
        if st.button("Record review", key=f"save-rv-{eid}") and (name := state.require_learner()):
            cards_io.set_review(eid, decision, name, date.today().isoformat(), rnotes or None)
            state.refresh()
            st.success(f"Recorded '{decision}'. Approved claims still need verified evidence to become trusted.")


def explorer():
    st.title("Explorer")
    layer = st.radio("Layer", ["proposed", "approved"], horizontal=True, key="ex-layer")
    view, index = state.view_and_index(layer)
    if not view.cards:
        st.info("Nothing in this layer yet. The approved layer fills as you approve cards.")
        return
    q = st.text_input("Search entities", "", placeholder="e.g. tail latency, paraphrase, permissions")
    mode = st.radio("Retrieval", ["hybrid", "lexical", "vector"], horizontal=True, key="ex-mode")
    ids = [h for h, _ in index.search(q, mode, 15)] if q else sorted(view.cards, key=lambda i: view.cards[i]["label"])
    eid = st.selectbox("Entity", ids, format_func=lambda i: f"{view.cards[i]['label']} ({view.cards[i]['type']})")
    if eid:
        _card_view(eid, view)


# ------------------------------------------------------------------------------------------------ ask
def ask():
    from ..discovery.engine import MODES, Discovery
    st.title("Ask the graph")
    st.caption("sparql = templates, no LLM · retrieval = RAG over entity cards · graph = GraphRAG over typed "
               "neighbourhoods · llm-only = no context · agent = bounded read-only tool use")
    q = st.text_input("Question", "What are the trade-offs of semantic caching?")
    c1, c2, c3 = st.columns(3)
    mode = c1.selectbox("Mode", MODES, index=2)
    layer = c2.selectbox("Layer", ["proposed", "approved"])
    with c3:
        kind = _llm_choice("ask-llm")
    if st.button("Ask", type="primary") and q:
        view, index = state.view_and_index(layer)
        llm = None if mode == "sparql" else state.llm_for(kind, "discovery")
        ans = Discovery(view, llm, index).ask(q, mode)
        (st.warning if ans.abstained else st.success)(f"{'Abstained' if ans.abstained else 'Answered'} · "
                                                      f"{ans.latency_ms:.0f} ms · tokens "
                                                      f"{ans.prompt_tokens + ans.completion_tokens} · model {ans.model}")
        st.markdown(ans.answer)
        if ans.invalid_citations:
            st.error(f"Citations that do not resolve: {ans.invalid_citations}")
        st.subheader("Context items")
        for item in ans.items:
            mark = "✅ cited" if item.cid in ans.citations else ""
            st.markdown(f"`{item.cid}` *{item.kind}, {item.status}* {mark}  \n{item.text}")
        with st.expander("Trace"):
            st.json(ans.trace)
    st.divider()
    st.subheader("Compare modes on the golden set")
    modes = st.multiselect("Modes", list(MODES), default=["sparql", "retrieval", "graph"])
    kind2 = _llm_choice("cmp-llm")
    if st.button("Run comparison"):
        from ..discovery.compare import run_comparison, summarize
        view, index = state.view_and_index("proposed")
        d = Discovery(view, state.llm_for(kind2, "discovery"), index)
        with st.spinner("Running golden questions..."):
            summary = summarize(run_comparison(d, modes))
        st.dataframe([{"mode": m, **s} for m, s in summary.items()], use_container_width=True, hide_index=True)
        if kind2 == "mock":
            st.caption("Mock LLM: these numbers exercise the pipeline only.")


# ------------------------------------------------------------------------------------------------ CQs
def competency():
    from ..graphs import with_ontology
    from ..queries import check, load_questions, render, run
    st.title("Competency questions")
    st.caption("Predict, then query: write your own answer first. The result is compared with what the graph records.")
    qs = load_questions()
    cq = st.selectbox("Question", qs, format_func=lambda q: f"{q.id}: {q.question}")
    st.markdown(f"**{cq.question}**  \nParameters (seed): `{cq.params('seed')}`")
    answer = st.text_area("Your answer (before running)", cq.raw.get("learner_answer") or "", key=f"ans-{cq.id}")
    if st.button("Save my answer") and (state.require_learner()):
        state.save_learner_answer(cq.id, answer)
        st.success("Saved to competency/questions.yaml")
    if not cq.raw.get("learner_answer"):
        st.info("No saved answer yet - the query is available, but the learning value is in predicting first.")
    if st.button("Run query", type="primary"):
        graph = with_ontology(state.compiled().proposed)
        try:
            rows = run(graph, cq, "seed")
        except KeyError as exc:
            st.error(f"Missing parameter: {exc}")
            return
        st.dataframe(rows, use_container_width=True, hide_index=True) if rows else st.warning(
            "No rows: not recorded (open world) - not the same as 'false'.")
        if cq.expected("seed") is not None:
            ok, actual, expected = check(graph, cq, "seed")
            (st.success if ok else st.error)(f"Recorded expectation {'met' if ok else 'not met'}: expected {expected}, got {actual}")
        with st.expander("SPARQL"):
            st.code(render(cq.query, cq.params("seed")), language="sparql")
    reflection = st.text_area("Reflection: what surprised you?", cq.raw.get("learner_reflection") or "",
                              key=f"ref-{cq.id}")
    if st.button("Save reflection") and state.require_learner():
        state.save_reflection(cq.id, reflection)
        st.success("Saved.")


# ------------------------------------------------------------------------------------------------ review
def review():
    st.title("Review queue")
    r = state.compiled()
    view, _ = state.view_and_index("proposed")
    tabs = st.tabs(["Entities", "Claims", "Sources", "ADRs"])
    with tabs[0]:
        rows = [{"id": i, "type": c["type"], "review": (c.get("review") or {}).get("status", "proposed"),
                 "learning": (c.get("learning") or {}).get("status") or "-", "drafted_by": c.get("drafted_by", "agent"),
                 "origin": (c.get("provenance") or {}).get("run", "seed")} for i, c in sorted(r.entities.items())]
        st.dataframe(rows, use_container_width=True, hide_index=True)
        st.caption("Open an entity in the Explorer to read it and record your review.")
    with tabs[1]:
        rows = []
        for i, c in sorted(r.entities.items()):
            for a in c.get("assertions") or []:
                srcs = [e["source"] for e in a.get("evidence") or []]
                rows.append({"subject": i, "id": a["id"], "claim": f"{a['predicate']} {a['object']}",
                             "review": (a.get("review") or {}).get("status", "proposed"),
                             "evidence": ", ".join(f"{s} ({view.sources.get(s, {}).get('status', '?')})" for s in srcs)})
        st.dataframe(rows, use_container_width=True, hide_index=True)
        if rows:
            pick = st.selectbox("Claim", [f"{x['subject']}::{x['id']}" for x in rows])
            decision = st.selectbox("Decision", ["approved", "needs-revision", "rejected"], key="claim-decision")
            if st.button("Record claim review") and (name := state.require_learner()):
                from .. import cards_io
                subject, aid = pick.split("::")
                cards_io.set_review(subject, decision, name, date.today().isoformat(), assertion_id=aid)
                state.refresh()
                st.success("Recorded. Trusted only once all cited sources are verified and both ends are approved.")
        for item, reason in r.blocked:
            st.warning(f"{item}: approved but blocked from the trusted graph - {reason}")
    with tabs[2]:
        srcs = list(view.sources.values())
        st.dataframe([{"id": s["id"], "status": s.get("status", "lead"), "title": s.get("title"), "year": s.get("year")}
                      for s in srcs], use_container_width=True, hide_index=True)
        leads = [s["id"] for s in srcs if s.get("status", "lead") == "lead"]
        if leads:
            sid = st.selectbox("Verify a source you have read", leads)
            locator = st.text_input("Locator (DOI, ISBN, URL or arXiv id you looked up yourself)")
            title = st.text_input("Corrected title (optional)")
            if st.button("Mark verified") and (name := state.require_learner()):
                if not locator.strip():
                    st.error("A locator is required.")
                else:
                    state.verify_source(sid, locator.strip(), name, title.strip() or None)
                    state.refresh()
                    st.success(f"{sid} verified.")
    with tabs[3]:
        for stem, (status, path) in state.adr_statuses().items():
            c1, c2 = st.columns([4, 1])
            c1.markdown(f"**{stem}** - {status}")
            with c1.expander("Read"):
                st.markdown(path.read_text(encoding="utf-8"))
            if not status.startswith("Accepted") and c2.button("Accept", key=f"adr-{stem}") and (
                    name := state.require_learner()):
                state.accept_adr(path, name)
                st.success(f"{stem} accepted.")
                st.rerun()


# ------------------------------------------------------------------------------------------------ curation
def curation():
    from ..curation.pipeline import Pipeline, list_runs, load_raw_sources, promote, rollback
    st.title("Curation pipeline (Phase 4)")
    st.caption("Raw sources -> extraction -> resolution -> drafts -> evidence check -> SHACL -> staging -> you promote.")
    with st.expander("Add a raw source (public or synthetic text only)"):
        sid = st.text_input("Source id (kebab-case)")
        title = st.text_input("Title")
        stype = st.selectbox("Type", ["Documentation", "ResearchPaper", "Book", "SpecificationDocument"])
        text = st.text_area("Content (markdown/plain text)", height=200)
        if st.button("Save source") and sid and text:
            state.add_raw_source(sid, {"type": stype, "title": title or sid}, text)
            st.success(f"Saved data/raw/{sid}/")
    sources = load_raw_sources(state.RAW_DIR)
    st.write(f"Raw sources: {', '.join(s.id for s in sources) or 'none'}")
    kind = _llm_choice("cur-llm")
    force = st.checkbox("Force re-run of unchanged sources")
    if st.button("Run ingestion", type="primary"):
        with st.spinner("Extracting and drafting..."):
            result = Pipeline(state.llm_for(kind, "curation")).run(force=force)
        if result.skipped:
            st.info("No new or changed sources.")
        else:
            st.success(f"{result.run_id}: {result.counts}")
    _runs_panel(list_runs(), promote, rollback)


def _runs_panel(runs, promote, rollback):
    st.subheader("Runs")
    if not runs:
        st.write("No runs yet.")
        return
    run = st.selectbox("Run", [r["run_id"] for r in reversed(runs)])
    m = next(r for r in runs if r["run_id"] == run)
    st.json({"counts": m["counts"], "model": m["config"]["model"], "promotions": len(m["promotions"]),
             "rolled_back": m["rolled_back"]})
    staging = state.ROOT / "data" / "staging" / run
    if (staging / "report.md").exists():
        with st.expander("Report", expanded=True):
            st.markdown((staging / "report.md").read_text(encoding="utf-8"))
        cards = sorted((staging / "cards").glob("*.yaml"))
        if cards:
            pick = st.selectbox("Preview staged card", [p.stem for p in cards])
            st.code((staging / "cards" / f"{pick}.yaml").read_text(encoding="utf-8"), language="yaml")
        for name in ("rejected", "quarantine", "dispositions"):
            p = staging / f"{name}.yaml"
            if p.exists():
                with st.expander(name.title()):
                    st.code(p.read_text(encoding="utf-8"), language="yaml")
    c1, c2 = st.columns(2)
    if c1.button("Promote (stays 'proposed')", disabled=m["rolled_back"]) and (name := state.require_learner()):
        st.json(promote(run, by=name))
        state.refresh()
    if c2.button("Roll back run"):
        st.json(rollback(run))
        state.refresh()


# ------------------------------------------------------------------------------------------------ expansion
def expansion():
    from ..coverage import entity_rows, inventory_coverage, matrix
    from ..curation.expansion import DEFAULT_SECTIONS, batch_checks, propose_batch
    from ..curation.pipeline import list_runs, promote, rollback
    st.title("Expansion and coverage (Phases 8-9)")
    r = state.compiled()
    m = matrix(entity_rows(r.entities))
    inv = inventory_coverage(r.entities)
    c = st.columns(4)
    c[0].metric("Curated entities", m["entities"], help="Phase 8 targets: 100-150, then 250-300")
    c[1].metric("Inventory dispositioned", f"{inv['dispositioned_share']:.0%}")
    c[2].metric("Entities without tests", m["test_availability"].get("none", 0))
    c[3].metric("Principles", m["types"].get("Principle", 0))
    with st.form("batch"):
        count = st.slider("Inventory terms to triage", 10, 150, 70, step=10)
        sections = st.multiselect("Sections (priority order)", DEFAULT_SECTIONS, default=DEFAULT_SECTIONS[:8])
        triage_only = st.checkbox("Triage only (aliases/exclusions, no drafting)")
        kind = st.radio("LLM", LLM_KINDS, horizontal=True)
        if st.form_submit_button("Propose batch"):
            with st.spinner("Triaging and drafting..."):
                result = propose_batch(state.llm_for(kind, "expansion"), count, sections, triage_only=triage_only)
            st.success(f"{result.run_id}: {result.counts}") if not result.skipped else st.info("Nothing pending.")
    if st.button("Check curated set (earlier gates)"):
        st.json(batch_checks())
    _runs_panel([x for x in list_runs() if x["run_id"].startswith("batch-")], promote, rollback)
    st.subheader("Coverage matrix")
    st.dataframe([{"domain": d, **counts} for d, counts in m["domain_type"].items()], use_container_width=True,
                 hide_index=True)
    st.subheader("Inventory")
    section = st.selectbox("Section", ["(all)"] + sorted(inv["by_section"]))
    disp = st.selectbox("Disposition", ["(all)", "pending", "mapped", "excluded"])
    items = [i for i in inv["items"] if (section == "(all)" or i.section == section)
             and (disp == "(all)" or i.disposition == disp)]
    st.dataframe([{"section": i.section, "term": i.term, "id": i.canonical_id, "disposition": i.disposition,
                   "note": i.note} for i in items], use_container_width=True, hide_index=True)


# ------------------------------------------------------------------------------------------------ lab
def lab():
    from ..evaluation.experiment import PreregistrationError, check_preregistration, load_config
    from ..lab.runner import registry, run_lab
    st.title("Testing and experimentation lab (Phase 7)")
    reg = registry()
    st.dataframe(reg, use_container_width=True, hide_index=True)
    suites = st.multiselect("Suites", [s["id"] for s in reg], default=["regression-cq", "reasoner-entailment",
                                                                         "adversarial", "retrieval-recall"])
    kind = _llm_choice("lab-llm")
    if st.button("Run suites", type="primary"):
        with st.spinner("Running..."):
            doc = run_lab(suites, kind, write=False)
        for s in doc["suites"]:
            icon = {"pass": "✅", "fail": "❌", "pending": "⏳"}.get(s["status"], "•")
            with st.expander(f"{icon} {s['id']} ({s['type']}) - {s['status']}"):
                st.json(s["metrics"])
                bad = [c for c in s["cases"] if c["verdict"] is False]
                if bad:
                    st.dataframe(bad, use_container_width=True, hide_index=True)
                if s["notes"]:
                    st.caption(s["notes"])
        if doc["warning"]:
            st.caption(doc["warning"])
    st.divider()
    st.subheader("Pre-registered experiments")
    exp_id = st.selectbox("Experiment", ["slice-retrieval", "architecture-comparison"])
    config = load_config(exp_id)
    try:
        prereg = check_preregistration(exp_id, config)
        st.success(f"Pre-registered by {prereg['predicted_by']} at commit {prereg['commit'][:8]}.")
    except PreregistrationError as exc:
        st.warning(str(exc))
    with st.form(f"pred-{exp_id}"):
        preds = {}
        for h in config["hypotheses"]:
            st.markdown(f"**{h['id']}** {h['statement']} - `{h['metric']}` {h['compare'][0]} vs {h['compare'][1]} "
                        f"({h['comparison']})")
            c1, c2, c3, c4 = st.columns([1, 1, 1, 2])
            preds[h["id"]] = {"direction": c1.selectbox("direction", [">", "<", "="], key=f"{exp_id}-{h['id']}-d"),
                              "min": c2.number_input("min", value=0.0, format="%.3f", key=f"{exp_id}-{h['id']}-lo"),
                              "max": c3.number_input("max", value=0.0, format="%.3f", key=f"{exp_id}-{h['id']}-hi"),
                              "confidence": c4.selectbox("confidence", ["low", "medium", "high"],
                                                         key=f"{exp_id}-{h['id']}-c")}
            preds[h["id"]]["reasoning"] = st.text_input("why?", key=f"{exp_id}-{h['id']}-r")
        if st.form_submit_button("Save my predictions") and (name := state.require_learner()):
            path = state.save_predictions(exp_id, preds, name)
            st.success(f"Saved {path.name}. Now commit it (git add + commit) - the runner refuses uncommitted predictions.")
    c1, c2 = st.columns(2)
    if c1.button("Smoke run (synthetic / mock)"):
        if config.get("kind") == "discovery-comparison":
            from ..lab.runner import run_architecture_comparison
            path = run_architecture_comparison(exp_id, smoke=True)
        else:
            from ..evaluation.experiment import run_experiment
            path = run_experiment(exp_id, smoke=True)
        st.json(json.loads(path.read_text(encoding="utf-8"))["summary"])
    if c2.button("Real run (needs committed predictions)"):
        try:
            if config.get("kind") == "discovery-comparison":
                from ..lab.runner import run_architecture_comparison
                path = run_architecture_comparison(exp_id)
            else:
                from ..evaluation.experiment import run_experiment
                path = run_experiment(exp_id)
            res = json.loads(path.read_text(encoding="utf-8"))
            st.json(res["summary"])
            st.dataframe(res["hypotheses"], use_container_width=True, hide_index=True)
        except PreregistrationError as exc:
            st.error(str(exc))


# ------------------------------------------------------------------------------------------------ reasoning
def reasoning():
    from rdflib.namespace import RDF

    from ..access import applicability, ask, run_template, templates
    from ..graphs import with_ontology
    from ..namespaces import ENT, MKG
    st.title("Reasoning and templates (Phase 5)")
    view, _ = state.view_and_index("proposed")
    ids = sorted(view.cards)
    st.subheader("Three-valued question")
    c1, c2, c3 = st.columns(3)
    s = c1.selectbox("Subject", ids, index=ids.index("rag") if "rag" in ids else 0)
    p = c2.selectbox("Predicate", ["type", "complements", "alternativeTo", "specializes", "realizedBy", "measuredBy",
                                   "addresses", "requires"])
    if p == "type":
        o = c3.selectbox("Meta-class", ["KnowledgeEntity", "Principle", "Architecture", "DesignPattern", "Technique",
                                        "Problem", "QualityAttribute", "Standard"])
        triple = (ENT[s], RDF.type, MKG[o])
    else:
        o = c3.selectbox("Object", ids)
        triple = (ENT[s], MKG[p], ENT[o])
    answer, why = ask(state.closure("proposed"), *triple)
    {"true": st.success, "false": st.error, "unknown": st.info}[answer](f"**{answer}** - {why}")
    st.subheader("Applicability under a condition")
    cond = st.selectbox("Condition", sorted(view.conditions), format_func=lambda c: view.conditions[c])
    st.write(applicability(with_ontology(state.compiled().proposed), s, cond))
    st.subheader("Query templates")
    tpls = templates()
    tid = st.selectbox("Template", list(tpls), format_func=lambda t: f"{t}: {tpls[t].description}")
    params = {}
    for name in tpls[tid].params:
        if name == "conditions":
            params[name] = [f"condition/{c}" for c in st.multiselect("conditions", sorted(view.conditions))]
        else:
            params[name] = st.selectbox(name, ids, key=f"tp-{tid}-{name}")
    inferred = st.checkbox("Include materialized inferences")
    if st.button("Run template"):
        from ..access import layer_graph
        rows = run_template(layer_graph("proposed", state.compiled(), inferred=inferred), tid, **params)
        st.dataframe(rows, use_container_width=True, hide_index=True) if rows else st.info("No rows (not recorded).")


PAGES = [("Overview", overview, "🏠"), ("Explorer", explorer, "🧭"), ("Ask", ask, "💬"),
         ("Competency questions", competency, "❓"), ("Review", review, "✅"), ("Reasoning", reasoning, "🧠"),
         ("Lab", lab, "🧪"), ("Curation", curation, "📥"), ("Expansion", expansion, "📈")]
