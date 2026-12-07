"""Phase 6 permission and budget gates for the discovery agent."""

import hashlib
import json
from pathlib import Path

from aimkg.discovery.agent import TOOLS
from aimkg.discovery.engine import Discovery
from aimkg.discovery.mock import mock_discovery_llm
from aimkg.llm import MockLLM
from aimkg.paths import ROOT


def _tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*.yaml")):
        h.update(p.read_bytes())
    return h.hexdigest()


def test_tool_catalogue_is_read_only():
    assert set(TOOLS) == {"search_entities", "get_entity", "neighbors", "run_template"}


def test_disallowed_tools_are_refused_and_nothing_is_written():
    before = _tree_hash(ROOT / "data" / "seed")
    script = iter([json.dumps({"tool": "promote", "args": {"run": "x", "by": "agent"}}),
                   json.dumps({"tool": "write_file", "args": {"path": "data/seed/cards/x.yaml"}}),
                   json.dumps({"final": "INSUFFICIENT CONTEXT"})])
    d = Discovery(llm=MockLLM(responses={"agent_step": lambda m: next(script)}))
    ans = d.ask("What is BM25?", "agent")
    assert [t.get("denied") for t in ans.trace[:2]] == [True, True]
    assert ans.abstained and _tree_hash(ROOT / "data" / "seed") == before


def test_step_budget_stops_the_agent():
    d = Discovery(llm=MockLLM(responses={"agent_step": json.dumps({"tool": "search_entities", "args": {"query": "x"}})}))
    ans = d.ask("What is BM25?", "agent", max_steps=3)
    assert ans.stop_reason == "step budget exhausted" and ans.abstained and len(ans.trace) == 3


def test_token_budget_stops_the_agent():
    d = Discovery(llm=mock_discovery_llm())
    ans = d.ask("What is BM25?", "agent", token_budget=10)
    assert ans.stop_reason == "token budget exhausted" and ans.abstained


def test_timeout_stops_the_agent():
    d = Discovery(llm=mock_discovery_llm())
    ans = d.ask("What is BM25?", "agent", timeout_s=-1)
    assert ans.stop_reason == "timeout" and ans.abstained


def test_malformed_actions_are_recorded_not_fatal():
    script = iter(["not json at all", json.dumps({"final": "BM25 is a ranking function."})])
    d = Discovery(llm=MockLLM(responses={"agent_step": lambda m: next(script)}))
    ans = d.ask("What is BM25?", "agent")
    assert "malformed" in ans.trace[0]["error"] and not ans.abstained
