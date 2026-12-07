"""Bounded, read-only discovery agent.

The agent may only call the tools in TOOLS (all read-only, all scoped to the Discovery's layer). Each call is a
step; the run stops on a final answer, max_steps, timeout or token budget. Anything else (unknown tools,
malformed JSON) is refused and recorded in the trace. Tool outputs become context items so citations resolve.
"""

import json
import time

from ..access import run_template, templates
from ..curation.normalize import parse_json
from .index import ContextItem, assemble_context

AGENT_SYSTEM = """You are a read-only research agent over a curated AI-engineering knowledge graph.
Reply with exactly ONE JSON object per turn, either a tool call or a final answer:
  {"tool": "<name>", "args": {...}}
  {"final": "<answer citing context items like [E3]>"}
Tools:
  search_entities {"query": str}            -> ranked entity ids and labels
  get_entity      {"id": str}               -> the entity card and its claims (adds context items)
  neighbors       {"id": str}               -> typed relations to other entities (adds context items)
  run_template    {"name": str, "params": {}} -> structured query results; names: %s
Rules: cite only context items returned by tools; keep claim conditions; say when items are "proposed" drafts;
if the graph does not contain the answer, return {"final": "INSUFFICIENT CONTEXT"}. Be economical with steps."""


def _tools(discovery):
    view = discovery.view

    def search_entities(query: str):
        hits = discovery.index.search(query, "hybrid", 5)
        return [], "\n".join(f"{eid}: {view.label(eid)} (score {s:.3f})" for eid, s in hits) or "no matches"

    def get_entity(id: str):
        if id not in view.cards:
            return [], f"unknown entity id {id!r}"
        items = [i for i in assemble_context(view, [id], hops=0, budget_tokens=900, include_neighbors=False)
                 if i.kind in ("entity", "claim", "distinction")]
        return items, None

    def neighbors(id: str):
        if id not in view.cards:
            return [], f"unknown entity id {id!r}"
        items = [i for i in assemble_context(view, [id], hops=0, budget_tokens=900) if i.kind == "relation"]
        return items, None

    def template(name: str, params: dict | None = None):
        if name not in templates():
            return [], f"unknown template {name!r}"
        rows = run_template(discovery.graph, name, **(params or {}))
        return [], json.dumps(rows[:15], ensure_ascii=False) if rows else "no rows (not recorded; not 'false')"

    return {"search_entities": search_entities, "get_entity": get_entity, "neighbors": neighbors,
            "run_template": template}


TOOLS = ("search_entities", "get_entity", "neighbors", "run_template")


def run_agent(discovery, question: str, max_steps: int = 6, timeout_s: float = 60.0, token_budget: int = 8000):
    if discovery.llm is None:
        raise RuntimeError("agent mode needs an LLM (use --llm mock for offline runs)")
    ans = discovery._new(question, "agent")
    tools = _tools(discovery)
    messages = [{"role": "system", "content": AGENT_SYSTEM % ", ".join(sorted(templates()))},
                {"role": "user", "content": f"Question: {question}"}]
    started = time.monotonic()
    for step in range(1, max_steps + 1):
        if time.monotonic() - started > timeout_s:
            ans.stop_reason = "timeout"
            break
        if ans.prompt_tokens + ans.completion_tokens >= token_budget:
            ans.stop_reason = "token budget exhausted"
            break
        r = discovery.llm.chat(messages, name="agent_step")
        ans.prompt_tokens += r.prompt_tokens
        ans.completion_tokens += r.completion_tokens
        messages.append({"role": "assistant", "content": r.text})
        try:
            action = parse_json(r.text)
            if not isinstance(action, dict):
                raise TypeError("not a JSON object")
        except (ValueError, TypeError) as exc:
            ans.trace.append({"step": step, "error": f"malformed action: {exc}"})
            messages.append({"role": "user", "content": "Observation: error - reply with one JSON object."})
            continue
        if "final" in action:
            ans.trace.append({"step": step, "final": True})
            ans.answer = str(action["final"]).strip()
            break
        name, args = action.get("tool"), action.get("args") or {}
        if name not in TOOLS:
            ans.trace.append({"step": step, "tool": name, "denied": True})
            messages.append({"role": "user", "content": f"Observation: tool {name!r} is not allowed. "
                                                        f"Allowed (read-only): {', '.join(TOOLS)}."})
            continue
        try:
            new_items, text = tools[name](**args)
        except TypeError as exc:
            new_items, text = [], f"bad arguments: {exc}"
        renumbered = []
        for item in new_items:
            renumbered.append(ContextItem(f"E{len(ans.items) + 1}", item.kind, item.entities, item.text, item.status,
                                          item.refs))
            ans.items.append(renumbered[-1])
        observation = text if text is not None else "\n".join(i.render() for i in renumbered) or "nothing found"
        ans.trace.append({"step": step, "tool": name, "args": args, "items": [i.cid for i in renumbered]})
        messages.append({"role": "user", "content": f"Observation:\n{observation}"})
    else:
        ans.stop_reason = "step budget exhausted"
    if not ans.answer:
        ans.answer = f"INSUFFICIENT CONTEXT: stopped ({ans.stop_reason}) before a final answer"
        ans.abstained = True
        return ans
    from .index import citations_in
    if ans.answer.startswith("INSUFFICIENT CONTEXT"):
        ans.abstained, ans.stop_reason = True, "abstained"
    valid = {i.cid for i in ans.items}
    cited = citations_in(ans.answer)
    ans.citations = [c for c in cited if c in valid]
    ans.invalid_citations = [c for c in cited if c not in valid]
    return ans
