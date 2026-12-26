"""Forecast, data quality, insights and the question box."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from .. import assistant, forecast as F
from .. import config as C
from .. import insights as I
from .. import theme as T
from ..formatting import num, pct
from .common import context


@st.cache_data(show_spinner="Fitting forecast models…", max_entries=16)
def _forecast(_orders, cities):
    return F.run(_orders[_orders.city.isin(cities)])


def forecast():
    data, f, _ = context()
    st.caption("Four weeks ahead, using all night history since launch. Only the city filter applies.")
    out = _forecast(data.orders, f.cities)
    if not out:
        return T.empty("Not enough night history to forecast.")
    y, fc, scores, best = out
    cols = st.columns(3)
    T.kpi(cols[0], "Next 4 weeks", num(fc.forecast.sum()), "forecast night orders", "Sum of the daily forecast.")
    T.kpi(cols[1], "Last 4 weeks", num(y[-28:].sum()), "actual night orders", "For comparison.")
    T.kpi(cols[2], "Hold-out error", pct(scores.holdout_mape_pct.iloc[0]), f"{best}", "Mean absolute percentage error on the last 14 days, which the model did not see.")
    fig = go.Figure()
    fig.add_scatter(x=pd.concat([fc.date, fc.date[::-1]]), y=pd.concat([fc.high, fc.low[::-1]]), fill="toself",
                    fillcolor="rgba(139,92,246,.18)", line=dict(width=0), name="95% range", hoverinfo="skip")
    fig.add_scatter(x=y.index, y=y.values, name="Actual", line=dict(color=T.DAY, width=2))
    fig.add_scatter(x=fc.date, y=fc.forecast, name="Forecast", line=dict(color=T.NIGHT, width=2, dash="dash"))
    T.style(fig, "Daily night orders: actual and forecast", 420, y="Orders")
    fig.update_yaxes(rangemode="tozero")
    T.chart(fig, fc.assign(date=fc.date.dt.date).round({"forecast": 0, "low": 0, "high": 0}), "fc_daily")
    weekly = fc.groupby((fc.index // 7) + 1)[["forecast"]].sum().round(0).reset_index().rename(columns={"index": "week_ahead"})
    a, b = st.columns(2)
    a.markdown("**Weekly totals**")
    a.dataframe(weekly, hide_index=True, width="stretch")
    b.markdown("**Models compared on the last 14 days**")
    b.dataframe(scores.round(2), hide_index=True, width="stretch")
    T.read("Eight weeks is a short history. It can't show festivals, seasons or a price change, so re-run this weekly. "
           "It assumes half of users keep free delivery, as in the test.")
    st.download_button("Download forecast (CSV)", fc.to_csv(index=False), "nightpulse_forecast.csv", "text/csv", on_click="ignore")


def quality():
    data, f, df = context()
    facts = data.facts
    st.caption("Audit of the whole raw file. Global filters don't change these counts.")
    items = [("Raw rows", "raw_rows", "as received"), ("Duplicates removed", "duplicates_removed", "one row per order_id"),
             ("Test orders excluded", "test_rows", "customer C_TEST_QA"), ("Clean delivered orders", "delivered", "used everywhere"),
             ("UTC rows converted", "utc_rows", "+5h30m to IST"), ("City labels corrected", "city_rows_fixed", f"{facts['city_variants']} spellings → 4"),
             ("Refunds linked", "refunds", "unique refund rows"), ("Cancellations set aside", "cancelled", "not delivered")]
    for row in (items[:4], items[4:]):
        cols = st.columns(4)
        for col, (label, key, note) in zip(cols, row):
            T.kpi(col, label, num(facts[key]), note, label)
    fn = data.funnel
    fig = go.Figure(go.Funnel(y=fn.stage, x=fn.rows, marker=dict(color=T.NIGHT), textinfo="value", connector=dict(fillcolor="#222A45")))
    T.chart(T.style(fig, "Before and after: from raw rows to clean orders", 360), fn, "dq_funnel")
    st.markdown("**Every issue, rows affected and the fix**")
    st.table(data.audit.rename(columns={"issue": "Issue", "rows_affected": "Rows affected", "fix": "Fix", "evidence": "How we checked"}).set_index("Issue"))
    T.read("Rows affected overlap (a duplicate can also have a UTC stamp), so they don't add up. The funnel shows the exact removals in order.")
    st.download_button("Download audit (CSV)", data.audit.to_csv(index=False), "data_quality_report.csv", "text/csv", on_click="ignore")
    st.subheader("Order status in the current selection")
    st.caption("Cancelled orders have no delivery or margin, so they are shown here only.")
    c = data.cancelled
    c = c[c.city.isin(f.cities) & c.ts_ist.dt.normalize().between(f.start, f.end)]
    c = c[c.ts_ist.dt.hour.map(C.hour_band).isin(f.bands)]
    if f.weeks:
        c = c[(((c.ts_ist.dt.normalize() - C.DATA_START).dt.days // 7) + 1).isin(f.weeks)]
    status = pd.DataFrame({"Status": ["Delivered", "Delivered with a refund", "Cancelled"],
                           "Orders": [len(df), int((df.refund_amount > 0).sum()), len(c)]})
    st.dataframe(status, hide_index=True, width="stretch")
    st.caption("Cancellations can't be split by experiment group, so that filter applies to delivered rows only.")


def intelligence():
    data, f, df = context()
    st.markdown("### NightPulse Intelligence")
    st.caption("Findings written by business rules from the filtered data. This is not a language model, so it can't make figures up.")
    items = I.generate(df, data.orders, data.users, f)
    if not items:
        return T.empty()
    cats = sorted({i["category"] for i in items})
    pick = st.pills("Category", cats, selection_mode="multi", default=cats) or cats
    cols = st.columns(2)
    for n, i in enumerate([i for i in items if i["category"] in pick]):
        T.card(i["tone"], i["category"].upper(), i["title"], i["text"], i["action"], cols[n % 2])
    d = I.decisions(df)
    if len(d):
        st.markdown("### Recommendations by city")
        for r in d.itertuples():
            T.card({"CONTINUE": "good", "OPTIMISE": "warn", "RECONSIDER": "bad"}[r.verdict], r.verdict, r.city, r.reason)


def ask():
    data, f, df = context()
    st.markdown("### Ask NightPulse")
    st.caption("Answers come from approved calculations on the current filters. It matches keywords, so ask one thing at a time.")
    cols = st.columns(4)
    for n, ex in enumerate(assistant.EXAMPLES):
        if cols[n % 4].button(ex, key=f"ex{n}", width="stretch"):
            st.session_state["question"] = ex
    typed = st.chat_input("Ask about margin, cities, hours, free delivery, store cost…")
    if typed:
        st.session_state["question"] = typed
    q = st.session_state.get("question")
    if q:
        res = assistant.answer(q, df, data.orders, data.users, data.stores, f)
        with st.chat_message("user"):
            st.write(q)
        with st.chat_message("assistant", avatar=str(C.ASSETS / "nightpulse_mark.png")):
            st.markdown(res["answer"].replace("$", "\\$"))
            if res["definition"]:
                st.caption("How it was calculated: " + res["definition"])
            if res["table"] is not None:
                st.dataframe(res["table"], hide_index=True, width="stretch")
