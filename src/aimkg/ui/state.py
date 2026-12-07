"""Shared UI state: cached graph loaders and learner-owned write actions (all guarded by the learner's name)."""

import re
from datetime import date
from pathlib import Path

import streamlit as st

from .. import cards_io
from ..compile import AGENT_NAMES, compile_workspace
from ..paths import ADR_DIR, COMPETENCY_FILE, EXPERIMENTS_DIR, ROOT, SEED

RAW_DIR = ROOT / "data" / "raw"


def learner() -> str | None:
    name = (st.session_state.get("learner") or "").strip()
    return None if not name or name.lower() in AGENT_NAMES else name


def require_learner() -> str | None:
    name = learner()
    if not name:
        st.warning("Enter your name in the sidebar first: this action is learner-owned (never 'agent').")
    return name


@st.cache_resource(show_spinner="Compiling the graph...")
def compiled():
    return compile_workspace(SEED)


@st.cache_resource(show_spinner="Building the entity index...")
def view_and_index(layer: str):
    from ..discovery.index import EntityIndex, KnowledgeView
    view = KnowledgeView.load(layer, compiled())
    return view, EntityIndex(view)


@st.cache_resource(show_spinner="Running the OWL 2 RL reasoner...")
def closure(layer: str):
    from ..reasoning import closure as rl_closure
    r = compiled()
    return rl_closure(r.proposed if layer == "proposed" else r.approved)


def refresh():
    st.cache_resource.clear()
    st.cache_data.clear()


def llm_for(kind: str, purpose: str):
    if kind == "mock":
        if purpose == "discovery":
            from ..discovery.mock import mock_discovery_llm
            return mock_discovery_llm()
        if purpose == "expansion":
            from ..curation.expansion import mock_expansion_llm
            return mock_expansion_llm()
        from ..curation.mock import mock_llm
        return mock_llm()
    from ..llm import get_llm
    return get_llm("remote")


# ------------------------------------------------------------------------------------------- learner writes

def save_learner_answer(cq_id: str, answer: str) -> None:
    doc = cards_io.load(COMPETENCY_FILE)
    for q in doc["questions"]:
        if q["id"] == cq_id:
            q["learner_answer"] = answer
            q["learner_answered_on"] = date.today().isoformat()
    cards_io.dump(doc, COMPETENCY_FILE)


def save_reflection(cq_id: str, text: str) -> None:
    doc = cards_io.load(COMPETENCY_FILE)
    for q in doc["questions"]:
        if q["id"] == cq_id:
            q["learner_reflection"] = text
    cards_io.dump(doc, COMPETENCY_FILE)


def verify_source(source_id: str, locator: str, by: str, title: str | None = None) -> None:
    doc = cards_io.load(SEED.sources_file)
    for s in doc["sources"]:
        if s["id"] == source_id:
            s["status"] = "verified"
            s["locator"] = locator
            s["verified_by"] = by
            s["verified_date"] = date.today().isoformat()
            if title:
                s["title"] = title
    cards_io.dump(doc, SEED.sources_file)


def adr_statuses() -> dict[str, tuple[str, Path]]:
    out = {}
    for path in sorted(ADR_DIR.glob("*.md")):
        m = re.search(r"^- Status: (.+)$", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
        out[path.stem] = (m.group(1) if m else "Unknown", path)
    return out


def accept_adr(path: Path, by: str) -> None:
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"^- Status: .+$", f"- Status: Accepted ({by}, {date.today().isoformat()})", text, count=1,
                  flags=re.MULTILINE)
    path.write_text(text, encoding="utf-8", newline="\n")


def save_predictions(exp_id: str, predictions: dict, by: str) -> Path:
    path = EXPERIMENTS_DIR / "predictions" / f"{exp_id}.yaml"
    doc = cards_io.load(path)
    doc["predicted_by"] = by
    doc["predicted_on"] = date.today().isoformat()
    for hid, p in predictions.items():
        for k, v in p.items():
            doc["predictions"][hid][k] = v
    cards_io.dump(doc, path)
    return path


def add_raw_source(source_id: str, meta: dict, text: str) -> Path:
    import yaml
    d = RAW_DIR / source_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "source.yaml").write_text(yaml.safe_dump({"id": source_id, **meta}, sort_keys=False), encoding="utf-8",
                                   newline="\n")
    (d / "content.md").write_text(text, encoding="utf-8", newline="\n")
    return d
