"""Deterministic offline policies for discovery (answers prefixed 'MOCK' so they are never mistaken for real ones)."""

import json
import re

from ..llm import MockLLM

ITEM = re.compile(r"^\[(E\d+)\] \((\w+), [\w-]+\) (.+)$", re.MULTILINE)


def answer(messages: list[dict]) -> str:
    user = messages[-1]["content"]
    items = ITEM.findall(user)
    if not items:
        return "INSUFFICIENT CONTEXT"
    q = set(re.findall(r"\w+", user.split("\n", 1)[0].lower())) - {"what", "is", "the", "a", "of", "to", "and", "does"}
    ranked = sorted(items, key=lambda it: -len(q & set(re.findall(r"\w+", it[2].lower()))))
    parts = [f"{text.split('. ')[0].rstrip('.')}. [{cid}]" for cid, _, text in ranked[:2]]
    return "MOCK answer: " + " ".join(parts)


def agent_policy(messages: list[dict]) -> str:
    question = messages[1]["content"].removeprefix("Question: ")
    observations = [m["content"] for m in messages[2:] if m["role"] == "user"]
    if not observations:
        return json.dumps({"tool": "search_entities", "args": {"query": question}})
    last = observations[-1]
    if len(observations) == 1:
        first = re.search(r"^([a-z0-9-]+): ", last.removeprefix("Observation:\n"), re.MULTILINE)
        if not first:
            return json.dumps({"final": "INSUFFICIENT CONTEXT"})
        return json.dumps({"tool": "get_entity", "args": {"id": first.group(1)}})
    cids = re.findall(r"^\[(E\d+)\] \(entity", last, re.MULTILINE)
    if not cids:
        return json.dumps({"final": "INSUFFICIENT CONTEXT"})
    sentence = ITEM.search(last).group(3).split(". ")[0].rstrip(".")
    return json.dumps({"final": f"MOCK agent answer: {sentence}. [{cids[0]}]"})


def mock_discovery_llm() -> MockLLM:
    return MockLLM(responses={"answer_retrieval": answer, "answer_graph": answer, "agent_step": agent_policy},
                   default="MOCK: I don't know.", model="mock-discovery")
