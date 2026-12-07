import streamlit as st

from . import state
from .pages import PAGES


def main():
    st.set_page_config(page_title="AI-MKG workbench", page_icon="🧭", layout="wide")
    with st.sidebar:
        st.text_input("Your name (learner)", key="learner", help="Required for any learner-owned write action")
        if st.button("Reload graph from files"):
            state.refresh()
        st.caption("Writes go to the YAML sources; run `uv run aimkg build` and commit when you are done.")
    nav = st.navigation([st.Page(fn, title=title, icon=icon, url_path=title.lower().replace(" ", "-"))
                         for title, fn, icon in PAGES])
    nav.run()
