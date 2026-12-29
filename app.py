"""Step 4: Streamlit app. Run with:  streamlit run app.py"""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent / "src"))
import metrics as m
from assistant import FIRST, LAST, ask, cash
from data_prep import monthly_cash


def inr(x):
    return f"INR {x:,.2f}"


def report(month):
    """Management report for one month, built only from calculated figures."""
    as_of = pd.Period(month, "M").end_time.normalize()
    c, r, p = cash(month, month), m.receivables(as_of), m.payables(as_of)
    lines = [f"# CashPilot management report: {month}", "", "## Performance",
             f"- Invoiced revenue: {inr(m.revenue(month))}",
             f"- Operating profit proxy (not audited): {inr(m.operating_profit_proxy(month))}",
             "", "## Cash",
             f"- Opening: {inr(c['opening_cash'])}", f"- Collections: {inr(c['collections'])}",
             f"- Supplier payments: {inr(-c['supplier_payments'])}",
             *[f"- {k}: {inr(v)}" for k, v in c["other_movements_by_category"].items()],
             f"- Closing: {inr(c['closing_cash'])} (change {inr(c['net_change'])})",
             "", f"## Balances on {as_of.date()}",
             f"- Receivables: {inr(r['outstanding'].sum())}",
             f"- Overdue: {inr(r.loc[r['days_overdue'] > 0, 'outstanding'].sum())}",
             f"- Payables: {inr(p['outstanding'].sum())}",
             "", "## Largest overdue customers",
             *[f"- {k}: {inr(v)}" for k, v in m.top_overdue_customers(5, as_of).items()]]
    return "\n".join(lines)


st.set_page_config(page_title="CashPilot AI", layout="wide")
st.title("CashPilot AI")
key = st.sidebar.text_input("Groq API key", type="password")
if st.sidebar.button("Clear chat"):
    st.session_state.clear()
st.session_state.setdefault("history", [])
st.session_state.setdefault("chat", [])

chat_tab, dash_tab, report_tab = st.tabs(["Chat", "Dashboard", "Report"])

with chat_tab:
    question = st.chat_input("Ask about revenue, cash, receivables or payables")
    if question:
        if not key:
            st.warning("Paste your Groq API key in the sidebar, then ask again.")
        else:
            try:
                from groq import Groq
                answer, results = ask(Groq(api_key=key), question, st.session_state.history)
                st.session_state.chat.append((question, answer, results))
            except Exception as err:
                st.error(f"Could not answer: {err}")
    for q, a, results in st.session_state.chat:
        st.chat_message("user").write(q)
        with st.chat_message("assistant"):
            st.write(a)
            if results:
                with st.expander("Evidence"):
                    st.json(results)

with dash_tab:
    trend = monthly_cash(m.T)
    trend.index = trend.index.astype(str)
    trend["revenue"] = [m.revenue(x) for x in trend.index]
    st.subheader("Closing cash")
    st.line_chart(trend["closing_cash"])
    st.subheader("Revenue and collections")
    st.line_chart(trend[["revenue", "collections"]])
    st.subheader("Largest overdue customers on 31 October 2026")
    st.bar_chart(m.top_overdue_customers(5))

with report_tab:
    months = pd.period_range(FIRST, LAST, freq="M").astype(str).tolist()
    month = st.selectbox("Month", months[::-1])
    text = report(month)
    st.markdown(text)
    st.download_button("Download report", text, f"cashpilot_report_{month}.md")
