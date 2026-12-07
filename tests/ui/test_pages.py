"""Headless smoke tests of every UI page (Streamlit AppTest)."""

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

from aimkg.ui.pages import PAGES

SCRIPT = """
import streamlit as st
from aimkg.ui import pages
st.session_state.setdefault("learner", "")
getattr(pages, "{fn}")()
"""


@pytest.mark.parametrize("fn", [fn.__name__ for _, fn, _ in PAGES])
def test_page_renders_without_exceptions(fn):
    at = AppTest.from_string(SCRIPT.replace("{fn}", fn), default_timeout=120).run()
    assert not at.exception, [e.value for e in at.exception]


def test_ask_page_answers_with_mock_sparql():
    at = AppTest.from_string(SCRIPT.replace("{fn}", "ask"), default_timeout=120).run()
    at.selectbox[0].set_value("sparql").run()
    at.button[0].click().run()
    assert not at.exception
    assert any("Answered" in s.value for s in at.success)


def test_learner_actions_require_a_name():
    at = AppTest.from_string(SCRIPT.replace("{fn}", "competency"), default_timeout=120).run()
    save = next(b for b in at.button if b.label == "Save my answer")
    save.click().run()
    assert any("learner-owned" in w.value for w in at.warning)


def test_explorer_shows_card_and_graph():
    at = AppTest.from_string(SCRIPT.replace("{fn}", "explorer"), default_timeout=120).run()
    at.text_input[0].set_value("tail latency").run()
    assert not at.exception and any("P95 latency" in h.value for h in at.header)
