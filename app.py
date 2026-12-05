from decimal import Decimal

import streamlit as st
from agents.report_generator import pdf
from config import DEMO, ProviderConfigError, rate_limit_message
from database.history import get, history, save
from rag.quick import LookupFailure
from research_service import run_for, answer_for
from database.policy import usage, limit, QuotaExceeded

if st.query_params.get("view") == "guest":
    from public_demo import main as public_demo
    public_demo()
    st.stop()

st.set_page_config(page_title="ImpireX · Research desk", page_icon="◈", layout="wide")
from studio import gate, controls, cover, LOGO
if "owner" not in st.session_state and st.button("Continue as guest"):
    st.query_params["view"] = "guest"
    st.rerun()
gate()
owner = st.session_state.owner


def clear_report():
    st.session_state.pop("report_id", None)


def error_message(exc):
    code = getattr(exc, "status_code", None)
    if isinstance(exc, (LookupFailure, QuotaExceeded, ProviderConfigError)):
        return str(exc)
    if code in (401, 403):
        return "Your model provider rejected access. Check the key, base URL and model in .env, then restart the app. Quick search works without a key."
    if code == 429:
        return rate_limit_message(exc)
    if code in (400, 404):
        return "Your provider could not accept this model or request. Check OPENAI_MODEL and OPENAI_BASE_URL, or use Quick search."
    if isinstance(exc, ValueError) and "OPENAI_API_KEY" in str(exc):
        return "Deep research needs a model key. Choose Quick search now, or configure .env and restart."
    return "The lookup could not finish. Check your connection and retry. For a model error, try Quick search."


with st.sidebar:
    st.markdown(LOGO, unsafe_allow_html=True)
    st.caption("Signed in as " + st.session_state.username)
    controls()
    mode = st.radio("Research method", ["Quick search", "Deep research"], on_change=clear_report)
    st.caption("Deep research sends your question and selected source passages to your configured AI provider.")
    usage_slot = st.empty()
    usage_slot.caption(f"Model requests today · {usage(owner)} / {limit()}")
    st.divider()
    records = dict(history(owner))
    if records:
        selected = st.selectbox("Saved reports", records, index=None, placeholder="Select a report",
                                format_func=lambda k: records[k])
        if selected and st.button("Open saved report"):
            st.session_state.report_id = selected

    st.divider()
    if st.button("Sign out", use_container_width=True):
        st.session_state.clear()
        st.rerun()

cover("Research studio", "Search public sources, compare evidence, or revisit a saved report.")
with st.form("research_request"):
    topic = st.text_input("Your question", placeholder="What would you like to investigate?", max_chars=500)
    submitted = st.form_submit_button("Search" if mode == "Quick search" else "Run deep research", type="primary")
with st.expander("Try an example"):
    cols = st.columns(2)
    silver = cols[0].button("India silver price", use_container_width=True)
    sample = cols[1].button("Explore the Atlas demo", use_container_width=True)
if records and not st.session_state.get("report_id") and not (submitted or silver or sample):
    st.subheader("Continue your research")
    for key, title in list(records.items())[:3]:
        if st.button(title, key=f"recent_{key}", use_container_width=True):
            st.session_state.report_id = key
if submitted or silver or sample:
    clear_report()
    question = DEMO if sample else "Current silver price in India" if silver else topic.strip()
    if not question:
        st.info("Type a question to begin.")
    else:
        with st.status("Checking sources…", expanded=False) as status:
            try:
                result = run_for(owner, question, "demo" if sample or mode == "Quick search" else "live",
                                  lambda name: st.write(name + " completed"))
                st.session_state.report_id = save(result, owner)
                status.update(label="Partial report saved" if result.get("kind")=="partial" else "Research complete", state="complete")
            except Exception as exc:
                status.update(label="Lookup incomplete", state="error")
                st.error(error_message(exc))

            finally:
                usage_slot.caption(f"Model requests today · {usage(owner)} / {limit()}")

current = st.session_state.get("report_id")
if current:
    report = get(current, owner)
    st.divider()
    label = {"partial": "Deep research · partial report", "benchmark": "Market benchmark", "web": "Web search"}.get(report.get("kind"), "Atlas demo · fictional" if report["mode"] == "demo" else "Deep research")
    st.caption(label)
    st.subheader(report["topic"])
    for warning in report.get("warnings", []):
        st.warning(warning)
    if report.get("kind") == "benchmark":
        kg = Decimal(str(report["per_kg"]))
        a, b = st.columns(2)
        a.metric("Silver 999 · per gram", f"₹{kg/1000:,.2f}")
        b.metric("Per kilogram", f"₹{kg:,.0f}")
        st.caption("Published rate · " + report["quote_date"] + " · " + report["analysis"])
        st.link_button("View IBJA source ↗", report["sources"][0]["url"])
    elif report.get("kind") == "web":
        st.caption("Source excerpts · open a result to read it in context")
        lead, *more = report["sources"]
        st.write(lead["abstract"])
        st.link_button(lead["title"] + " ↗", lead["url"])
        if more:
            with st.expander(f"Explore {len(more)} more sources"):
                for source in more:
                    st.write(source["abstract"])
                    st.link_button(source["title"] + " ↗", source["url"])
    else:
        st.write(report["conclusion"])
        a, b, c = st.columns(3)
        a.metric("Sources", len(report["sources"]))
        b.metric("Claims assessed", len(report["findings"]))
        c.metric("Conflicting claims", sum(f["status"] == "conflicting evidence" for f in report["findings"]))
        st.caption(report["analysis"])
        if report.get("coverage"):
            st.caption(report["coverage"])
        st.caption("A supporting quote can still be misinterpreted. Inspect the passage and its source before relying on a claim.")
        with st.expander("Inspect findings and evidence"):
            statuses = list(dict.fromkeys(f["status"] for f in report["findings"]))
            selected_status = st.radio("Filter evidence", ["All"] + statuses, horizontal=True, key=f"evidence_{current}")
            for f in report["findings"]:
                if selected_status != "All" and f["status"] != selected_status:
                    continue
                st.markdown("**" + f["status"].capitalize() + "** · " + f["claim"])
                for e in f["evidence"]:
                    st.write(f'[{e["source"]}] {e["stance"]} · {e["quote"]}')
            for s in report["sources"]:
                st.write(f'[{s["id"]}] {s["title"]}')
                st.caption(" · ".join(s["signals"]))
                if s["url"]:
                    st.write(s["url"])
    st.download_button("Download report PDF", pdf(report), "research-report.pdf", "application/pdf")
    messages = st.session_state.setdefault(f"chat_{current}", [])
    for role, message in messages:
        st.chat_message(role).write(message)
    if q := st.chat_input("Ask about these sources", max_chars=1000):
        try:
            messages.extend([("user", q), ("assistant", answer_for(owner, report, q))])
            st.rerun()
        except Exception as exc:
            st.error(error_message(exc))
