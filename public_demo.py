"""LinkedIn showcase: a public, session-only entry point with no model calls."""
import time
import streamlit as st
from agents.report_generator import pdf
from config import DEMO
from rag.quick import quick_report, silver_question, silver_report, LookupFailure
from workflow.graph import research
from studio import style, cover


def main():
    st.set_page_config(page_title="ImpireX · Public research demo", layout="wide")
    style(False)
    cover("Research studio", "Try a public-source search or explore how two sources can disagree.")
    with st.form("public_search"):
        topic = st.text_input("Your question", max_chars=500, placeholder="How do solar panels work?")
        search = st.form_submit_button("Search public sources", type="primary")
    atlas = st.button("Explore the Atlas demo")
    if atlas:
        st.session_state.result = research(DEMO, "demo")
    elif search:
        st.session_state.pop("result", None)
        topic = topic.strip()
        if not topic:
            st.info("Enter a research question.")
        elif time.monotonic() < st.session_state.get("next_lookup",0):
            st.info("Please wait a few seconds before the next lookup.")
        else:
            st.session_state.next_lookup = time.monotonic()+10
            try:
                with st.spinner("Looking up public sources…"):
                    st.session_state.result = silver_report(topic) if silver_question(topic) else quick_report(topic)
            except LookupFailure as exc:
                st.warning(str(exc))
    r = st.session_state.get("result")
    if r:
        st.header(r["topic"])
        st.caption("Fictional example" if r["mode"]=="demo" else r["analysis"])
        st.text(r["conclusion"])
        for w in r.get("warnings",[]):
            st.warning(w)
        for f in r["findings"]:
            with st.expander(f["status"].capitalize()+" · "+f["claim"]):
                for e in f["evidence"]:
                    st.text(f'[{e["source"]}] {e["quote"]}')
                if not f["evidence"]:
                    st.caption("No supporting passage found.")
        with st.expander("Sources"):
            for source in r["sources"]:
                st.text(f'[{source["id"]}] {source["title"]}')
                st.text(source["abstract"])
                if source["url"]:
                    st.link_button("Open source "+source["id"],source["url"])
        st.download_button("Download report PDF",pdf(r),"research-report.pdf","application/pdf")
    st.caption("Guest results last for this browser session. Search questions are sent to public search providers.")


if __name__=="__main__":
    main()
