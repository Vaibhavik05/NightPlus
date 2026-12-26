"""Executive overview, night vs day, cities and unit economics."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from .. import config as C
from .. import insights as I
from .. import metrics as M
from .. import theme as T
from ..formatting import inr, inr2, num, pct
from .common import context

PERIOD_COLORS = {True: T.NIGHT, False: T.DAY}
PERIOD_NAMES = {True: "Night", False: "Day"}


def _split(df):
    return df[df.is_night & df.since_launch], df[~df.is_night]


def _delta(cur, prev, key, kind="pct", higher_good=True):
    if prev is None or prev.get("orders", 0) == 0:
        return None
    a, b = cur[key], prev[key]
    if pd.isna(a) or pd.isna(b):
        return None
    diff = a - b
    if kind == "pct":
        if not b:
            return None
        text = f"{diff / abs(b):+.1%}"
    elif kind == "pp":
        text = f"{diff:+.1f} pts"
    else:
        text = f"{'+' if diff >= 0 else '−'}{inr2(abs(diff))}"
    return f"{'▲' if diff >= 0 else '▼'} {text} vs previous period", (diff >= 0) == higher_good


def _weekly(df):
    w = M.by(df, ["week", "is_night"])
    w["period"] = w.is_night.map(PERIOD_NAMES)
    w["week_start"] = C.DATA_START + pd.to_timedelta((w.week.astype(int) - 1) * 7, unit="D")
    return w


def _bars_night_day(t, col, title, fmt, key, where):
    fig = go.Figure(go.Bar(x=t.period, y=t[col], marker_color=[T.NIGHT if p == "Night" else T.DAY for p in t.period],
                           text=[fmt(v) for v in t[col]], textposition="outside", cliponaxis=False,
                           hovertemplate="%{x}: %{text}<extra></extra>"))
    T.style(fig, title, 300)
    T.chart(fig, key=key, where=where)


def overview():
    data, f, df = context()
    if df.empty:
        return T.empty()
    k = M.kpis(df)
    prev_df = M.previous_period(data.orders, f)
    prev = M.kpis(prev_df) if prev_df is not None else None
    cols = st.columns(3)
    T.kpi(cols[0], "Total delivered orders", num(k["orders"]), f"{num(k['customers'])} customers",
          "Delivered orders after removing duplicates, test orders, refunds and cancellations.", delta=_delta(k, prev, "orders"))
    T.kpi(cols[1], "Net GMV", inr(k["net_gmv"]), f"GMV {inr(k['gmv'])} less linked refunds",
          "Value of goods sold minus refunds. This is not Zippto's revenue.", delta=_delta(k, prev, "net_gmv"))
    T.kpi(cols[2], "Average order value", inr2(k["aov"]), "Average GMV per delivered order",
          "GMV ÷ delivered orders, before discounts.", delta=_delta(k, prev, "aov"))
    T.kpi(cols[0], "Contribution margin / order", inr2(k["margin"]), f"{inr(k['total_margin'])} in total",
          "22% of (GMV − discount) + delivery fee − rider − packaging − night store cost.",
          tone="good" if k["margin"] >= 0 else "bad", delta=_delta(k, prev, "margin", "inr"))
    T.kpi(cols[1], "On-time delivery", pct(k["on_time"]), "Within promised minutes (10 by day, 15 at night)",
          "Share of orders delivered inside the promise made to that order.", delta=_delta(k, prev, "on_time", "pp"))
    T.kpi(cols[2], "Customer repeat rate", pct(k["repeat"]), "Customers with 2+ orders in this selection",
          "Repeaters ÷ customers with at least one order. Longer periods naturally score higher.",
          delta=_delta(k, prev, "repeat", "pp"))
    if prev is None:
        st.caption("No period comparison: there isn't an equal-length window before this selection, or specific weeks are picked.")

    night, day = _split(df)
    st.subheader("The night question")
    if len(night):
        nm = night.contribution.mean()
        T.card("good" if nm >= 0 else "bad", "BOTTOM LINE",
               f"Night delivery is {'profitable' if nm >= 0 else 'loss-making'}: {inr2(nm)} per order",
               f"{num(len(night))} night orders add {inr(night.contribution.sum())}."
               + (f" Day orders earn {inr2(day.contribution.mean())} each." if len(day) else ""))
        st.markdown("**Business decision panel** · night operations by city")
        d = I.decisions(df)
        cols = st.columns(3)
        help_text = {"CONTINUE": ("good", "Economics support it"), "OPTIMISE": ("warn", "Close the gap before scaling"),
                     "RECONSIDER": ("bad", "Current economics don't work")}
        for col, (verdict, (tone, sub)) in zip(cols, help_text.items()):
            part = d[d.verdict == verdict]
            col.markdown(f"**{verdict}** · {sub}")
            if part.empty:
                col.caption("No city in this group for the current selection.")
            for r in part.itertuples():
                T.card(tone, verdict, r.city, r.reason, where=col)
        st.caption(f"Rule: CONTINUE if margin ≥ 0. OPTIMISE if break-even needs at most {I.CLOSABLE_GAP}× today's volume. "
                   "Otherwise RECONSIDER.")
    else:
        T.empty("No night orders in this selection. Night delivery began on 28 September 2026.")

    w = _weekly(df)
    a, b = st.columns(2)
    for col, field, title, ylab, key in [(a, "orders", "Weekly delivered orders", "Orders", "ov_orders"),
                                         (b, "margin", "Weekly contribution per order", "₹ per order", "ov_margin")]:
        fig = go.Figure()
        for is_night in (False, True):
            s = w[w.is_night == is_night]
            if len(s):
                fig.add_scatter(x=s.week_start, y=s[field], name=PERIOD_NAMES[is_night], mode="lines+markers",
                                line=dict(color=PERIOD_COLORS[is_night], width=2), marker=dict(size=8))
        T.style(fig, title, y=ylab)
        T.chart(fig, w[["week_start", "period", field]], key, col)


def night_day():
    _, f, df = context()
    if df.empty:
        return T.empty()
    night, day = _split(df)
    if night.empty or day.empty:
        T.empty("Comparison needs both night and day orders. Showing what the selection contains.")
    rows = []
    for name, part in (("Night", night), ("Day", day)):
        if len(part):
            rows.append({"period": name, **M.kpis(part)})
    t = pd.DataFrame(rows)
    cols = st.columns(len(t))
    for col, r in zip(cols, t.itertuples()):
        T.card("good" if r.margin >= 0 else "bad", r.period.upper(), f"{inr2(r.margin)} contribution per order",
               f"{num(r.orders)} orders · GMV {inr(r.gmv)} · AOV {inr2(r.aov)} · on-time {pct(r.on_time)} · "
               f"refunds {pct(r.refund_rate, 2)} of GMV · repeat customers {pct(r.repeat)}", where=col)
    a, b, c = st.columns(3)
    _bars_night_day(t, "orders", "Delivered orders", num, "nd_orders", a)
    _bars_night_day(t, "gmv", "GMV", inr, "nd_gmv", b)
    _bars_night_day(t, "aov", "Average order value", inr2, "nd_aov", c)
    a, b, c = st.columns(3)
    _bars_night_day(t, "margin", "Contribution per order", inr2, "nd_margin", a)
    _bars_night_day(t, "on_time", "On-time %", pct, "nd_ontime", b)
    _bars_night_day(t, "refund_rate", "Refunds as % of GMV", lambda v: pct(v, 2), "nd_refund", c)
    T.read("On-time % is not like for like: night orders are promised in 15 minutes and day orders in 10. "
           "Night deliveries actually take longer on average.")

    h = M.by(df, "hour")
    colors = [T.NIGHT if x < 4 else T.DAY for x in h.hour]
    a, b = st.columns(2)
    fig = go.Figure(go.Bar(x=h.hour, y=h.orders, marker_color=colors, hovertemplate="%{x}:00 · %{y:,} orders<extra></extra>"))
    T.chart(T.style(fig, "Orders by hour of day (purple = night)", x="Hour (IST)", y="Orders"), h[["hour", "orders"]], "nd_hour", a)
    fig = go.Figure(go.Bar(x=h.hour, y=h.margin, marker_color=[T.GOOD if v >= 0 else T.BAD for v in h.margin],
                           hovertemplate="%{x}:00 · ₹%{y:.2f} per order<extra></extra>"))
    T.chart(T.style(fig, "Contribution per order by hour", x="Hour (IST)", y="₹ per order"),
            h[["hour", "margin", "variable_margin"]].round(2), "nd_hourm", b)
    T.read("Demand falls sharply after 1 am, but the store is paid for the whole night. Closing a single hour would not save the ₹2,300; "
           "only running fewer store-nights does.")

    a, b = st.columns(2)
    if len(night):
        nw = M.by(night, "week")
        fig = go.Figure(go.Scatter(x=nw.week, y=nw.orders, mode="lines+markers", line=dict(color=T.NIGHT, width=2),
                                   marker=dict(size=8), hovertemplate="Week %{x}: %{y:,} orders<extra></extra>"))
        T.style(fig, "Night demand by week", x="Week", y="Night orders")
        fig.update_yaxes(rangemode="tozero")
        T.chart(fig, nw[["week", "orders"]], "nd_trend", a)
    fig = go.Figure()
    costs = [("Net revenue", "net_revenue"), ("Rider", "rider_cost"), ("Packaging", "packaging_cost"), ("Night store", "store_cost")]
    for name, part, color in (("Night", night, T.NIGHT), ("Day", day, T.DAY)):
        if len(part):
            fig.add_bar(name=name, x=[c for c, _ in costs], y=[part[c].mean() for _, c in costs], marker_color=color,
                        hovertemplate="%{x}: ₹%{y:.2f}<extra>" + name + "</extra>")
    T.chart(T.style(fig, "Revenue versus costs, per order", y="₹ per order"), key="nd_revcost", where=b)


def cities():
    data, f, df = context()
    if df.empty:
        return T.empty()
    night, _ = _split(df)
    total = M.by(df, "city")
    share = df.groupby("city").is_night.mean() * 100
    repeat = df.groupby("city").apply(M.repeat_rate, include_groups=False)
    nb = M.by(night, "city").set_index("city") if len(night) else pd.DataFrame(columns=["aov", "margin", "orders"])
    t = pd.DataFrame({
        "City": total.city, "Delivered orders": total.orders, "Net GMV": total.net_gmv, "Night share %": total.city.map(share),
        "Night AOV": total.city.map(nb.aov), "Night margin / order": total.city.map(nb.margin),
        "Refund rate %": total.refund_rate, "On-time %": total.on_time, "Repeat rate %": total.city.map(repeat),
    }).sort_values("Net GMV", ascending=False)

    if len(night):
        worst = nb.margin.idxmin()
        T.card("bad" if nb.margin.min() < 0 else "good", "MOST NEGATIVE NIGHT MARGIN" if nb.margin.min() < 0 else "LOWEST NIGHT MARGIN",
               f"{worst}: {inr2(nb.margin[worst])} per night order",
               f"Total night contribution in {worst} is {inr(night[night.city == worst].contribution.sum())}.")

    st.markdown("**City scorecard** · select a row to drill down")
    ev = st.dataframe(t, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="city_table",
                      column_config={"Net GMV": st.column_config.NumberColumn("Net GMV (₹)", format="%.0f"),
                                     "Night AOV": st.column_config.NumberColumn("Night AOV (₹)", format="%.2f"),
                                     "Night margin / order": st.column_config.NumberColumn("Night margin / order (₹)", format="%.2f"),
                                     **{c: st.column_config.NumberColumn(format="%.2f%%")
                                        for c in ["Night share %", "Refund rate %", "On-time %", "Repeat rate %"]}})
    a, b = st.columns(2)
    for col, field, title, fmt, key in [(a, "Net GMV", "Net GMV ranking", inr, "ct_gmv"),
                                        (b, "Night margin / order", "Night margin per order ranking", inr2, "ct_margin")]:
        s = t.dropna(subset=[field]).sort_values(field)
        if len(s):
            colors = [T.SOFT] * len(s) if field == "Net GMV" else [T.GOOD if v >= 0 else T.BAD for v in s[field]]
            fig = go.Figure(go.Bar(x=s[field], y=s.City, orientation="h", marker_color=colors, text=[fmt(v) for v in s[field]],
                                   textposition="auto", hovertemplate="%{y}: %{text}<extra></extra>"))
            T.chart(T.style(fig, title, 300), key=key, where=col)

    if len(night):
        s = M.night_store_economics(df, data.stores)
        fig = go.Figure(go.Scatter(x=s.orders_per_night, y=s.own_margin_per_order, mode="markers+text", text=s.city.str[:3] + " " + s.store_id.str[-2:],
                                   textposition="top center", textfont=dict(size=10, color=T.MUTED),
                                   marker=dict(size=12, color=[T.GOOD if v >= 0 else T.BAD for v in s.own_margin_per_order],
                                               line=dict(width=2, color=T.CARD)),
                                   hovertemplate="%{text}<br>%{x:.1f} orders a night<br>₹%{y:.2f} per order<extra></extra>"))
        fig.add_hline(y=0, line_dash="dot", line_color=T.MUTED)
        T.chart(T.style(fig, "Night stores: volume versus profitability", 420, x="Night orders per store-night", y="₹ per order, after own store cost"),
                s.round(2), "ct_scatter")
        T.read("Stores separate by volume, not basket size. Each needs roughly "
               f"{s.breakeven_orders_per_night.median():.0f} orders a night to cover its own ₹2,300.")

    st.subheader("Drill into a city")
    rows = ev.selection.rows if ev and ev.selection else []
    names = list(t.City)
    if rows:
        st.session_state["drill_city"] = names[rows[0]]
    if st.session_state.get("drill_city") not in names:
        st.session_state["drill_city"] = names[0]
    city = st.selectbox("City", names, key="drill_city")
    part = df[df.city == city]
    k = M.kpis(part)
    cols = st.columns(4)
    T.kpi(cols[0], "Orders", num(k["orders"]), city, "Delivered orders in this selection.")
    T.kpi(cols[1], "Net GMV", inr(k["net_gmv"]), "after refunds", "GMV minus linked refunds.")
    T.kpi(cols[2], "Margin / order", inr2(k["margin"]), "all hours selected", "Contribution per order.", "good" if k["margin"] >= 0 else "bad")
    T.kpi(cols[3], "On-time", pct(k["on_time"]), "within promise", "Delivered within promised minutes.")
    store = M.by(part, ["store_id", "is_night"])
    store["period"] = store.is_night.map(PERIOD_NAMES)
    a, b = st.columns([1.2, 1])
    a.markdown("**Level 2 · stores**")
    a.dataframe(store[["store_id", "period", "orders", "net_gmv", "aov", "margin", "on_time"]].round(2), hide_index=True, width="stretch")
    sid = b.selectbox("Level 3 · pick a store to see its days", sorted(part.store_id.unique()))
    days = M.by(part[part.store_id == sid], ["order_date", "is_night"])
    days["period"] = days.is_night.map(PERIOD_NAMES)
    days["order_date"] = days.order_date.dt.date
    b.dataframe(days[["order_date", "period", "orders", "margin", "on_time"]].round(2), hide_index=True, width="stretch")


SHORT = {"Cost of goods (78%)": "Goods", "Discounts (net of goods share)": "Discount", "Delivery fee": "Fee",
         "Packaging": "Pack", "Night store": "Store", "Contribution": "Margin"}


def _waterfall_fig(part, title):
    steps = M.waterfall(part)
    fig = go.Figure(go.Waterfall(
        x=[SHORT.get(s[0], s[0]) for s in steps], y=[s[1] for s in steps],
        measure=["absolute"] + ["relative"] * (len(steps) - 2) + ["total"],
        text=[inr2(s[1]) for s in steps], textposition="outside", cliponaxis=False,
        increasing=dict(marker=dict(color=T.GOOD)), decreasing=dict(marker=dict(color=T.BAD)),
        totals=dict(marker=dict(color=T.SOFT)), connector=dict(line=dict(color=T.GRID)),
        hovertemplate="%{x}: %{text}<extra></extra>"))
    return T.style(fig, title, 420, y="₹ per order"), pd.DataFrame(steps, columns=["step", "rupees_per_order"]).round(2)


def economics():
    data, f, df = context()
    if df.empty:
        return T.empty()
    night, day = _split(df)
    st.caption("Contribution = 22% × (GMV − discount) + delivery fee − rider cost for that hour − ₹7 packaging − night store share. "
               "GMV is what the customer's basket is worth; net revenue is the part Zippto keeps.")
    tabs = st.columns(2)
    for col, part, name in ((tabs[0], night, "Night"), (tabs[1], day, "Day")):
        if len(part):
            fig, data_t = _waterfall_fig(part, f"{name}: from GMV to contribution, per order")
            T.chart(fig, data_t, f"ue_wf_{name}", col)
        else:
            col.info(f"No {name.lower()} orders in this selection.")

    t = []
    for name, part in (("Night", night), ("Day", day)):
        if len(part):
            t.append({"": name, "Orders": len(part), "Avg GMV": part.gmv.mean(),
                      "Gross margin on goods": C.GROSS_MARGIN * part.gmv.mean(), "Discount cost": C.GROSS_MARGIN * part.discount.mean(),
                      "Delivery fee": part.delivery_fee.mean(), "Net revenue": part.net_revenue.mean(), "Rider": part.rider_cost.mean(),
                      "Packaging": part.packaging_cost.mean(), "Night store": part.store_cost.mean(), "Contribution": part.contribution.mean()})
    table = pd.DataFrame(t).set_index("").T
    st.dataframe(table.style.format("{:,.2f}"), width="stretch")

    matrix = M.by(df, ["hour_band", "city"])
    piv = matrix.pivot(index="city", columns="hour_band", values="margin").reindex(columns=[b for b in C.HOUR_BANDS if b in matrix.hour_band.unique()])
    a, b = st.columns(2)
    lim = np.nanmax(np.abs(piv.values))
    heat = dict(colorscale=[[0, T.BAD], [0.5, "#3A4158"], [1, T.GOOD]], zmid=0, zmin=-lim, zmax=lim, xgap=2, ygap=2,
                texttemplate="%{z:.0f}", colorbar=dict(title="₹"))
    fig = go.Figure(go.Heatmap(z=piv.values, x=piv.columns, y=piv.index, hovertemplate="%{y} · %{x}: ₹%{z:.2f}<extra></extra>", **heat))
    T.chart(T.style(fig, "Contribution per order: city × hour band"), piv.round(2).reset_index(), "ue_heat", a)
    hm = M.city_hour_matrix(df).pivot(index="city", columns="hour", values="margin")
    fig = go.Figure(go.Heatmap(z=hm.values, x=[f"{h:02d}" for h in hm.columns], y=hm.index,
                               hovertemplate="%{y} · %{x}:00: ₹%{z:.2f}<extra></extra>", **{**heat, "texttemplate": None}))
    T.chart(T.style(fig, "Night profitability heatmap: city × hour", x="Hour (IST)"), hm.round(2).reset_index(), "ue_heat_hour", b)

    a, b = st.columns(2)
    if len(night):
        c = M.by(night, "city")
        fig = go.Figure()
        for name, field, color in [("Rider", "rider_cost", T.DAY), ("Packaging", "packaging_cost", T.MUTED), ("Night store", "store_cost", T.NIGHT)]:
            fig.add_bar(name=name, x=c.city, y=c[field], marker_color=color, marker_line=dict(width=1, color=T.CARD))
        fig.add_scatter(name="Net revenue", x=c.city, y=c.net_revenue, mode="markers",
                        marker=dict(symbol="line-ew", size=44, line=dict(width=3, color=T.TEXT)))
        fig.update_layout(barmode="stack")
        T.chart(T.style(fig, "Night cost stack versus net revenue", y="₹ per order"),
                c[["city", "net_revenue", "rider_cost", "packaging_cost", "store_cost", "margin"]].round(2), "ue_stack", a)
    w = _weekly(df)
    fig = go.Figure()
    for is_night in (False, True):
        s = w[w.is_night == is_night]
        if len(s):
            fig.add_scatter(x=s.week, y=s.margin, name=PERIOD_NAMES[is_night], mode="lines+markers",
                            line=dict(color=PERIOD_COLORS[is_night], width=2), marker=dict(size=8))
    fig.add_hline(y=0, line_dash="dot", line_color=T.MUTED)
    T.chart(T.style(fig, "Contribution per order by week", x="Week", y="₹ per order"), w[["week", "period", "margin"]].round(2), "ue_trend", b)

    if not len(night):
        return
    st.subheader("Fixed cost visibility")
    nights = night.order_date.nunique()
    cols = st.columns(3)
    T.kpi(cols[0], "Night store cost in selection", inr(night.store_cost.sum()), f"across {nights} nights",
          "₹2,300 × night-enabled stores × nights, including nights with no orders.")
    T.kpi(cols[1], "Store cost per night order", inr2(night.store_cost.mean()), "allocated share", "Fixed bill ÷ night orders, by city and night.")
    T.kpi(cols[2], "Margin before store cost", inr2(night.contribution.mean() + night.store_cost.mean()), "per night order",
          "If this is positive, the problem is fixed cost and volume, not the order itself.",
          "good" if night.contribution.mean() + night.store_cost.mean() >= 0 else "bad")

    st.subheader("What would it take to break even?")
    st.caption("A calculator, not a forecast. You set the assumptions. Cutting stores assumes the others can absorb the orders "
               "within the 15-minute promise, which this data cannot confirm.")
    c1, c2, c3 = st.columns(3)
    fee_choice = c1.selectbox("Night delivery fee", ["Current mix", "₹0", "₹15", "₹25", "₹35"])
    stores_n = c2.selectbox("Night stores per city", [4, 3, 2])
    volume = c3.slider("Change in night orders (%)", -40, 60, -7 if fee_choice in ("₹25", "₹35") else 0, key=f"vol_{fee_choice}",
                       help="The test showed control users placed about 13% fewer night orders than free-delivery users, "
                            "so ending the offer for everyone is roughly −7% on today's blended volume.")
    c1, c2, c3 = st.columns(3)
    rider = c1.slider("Change in night rider cost (%)", -30, 30, 0)
    store_cost = c2.slider("Store cost per night (₹)", 1500, 3000, int(C.STORE_NIGHT_COST), 100)
    aov = c3.slider("Change in night basket size (%)", -15, 25, 0)
    fee = None if fee_choice == "Current mix" else float(fee_choice[1:])
    sim = M.simulate_night(night, data.stores, fee, rider / 100, store_cost, stores_n, volume / 100, aov / 100)
    base = M.simulate_night(night, data.stores)
    c1, c2, c3 = st.columns(3)
    T.kpi(c1, "Scenario margin / night order", inr2(sim["margin_per_order"]), f"today {inr2(base['margin_per_order'])}",
          "Per order after all costs.", "good" if sim["margin_per_order"] >= 0 else "bad")
    T.kpi(c2, "Scenario total for this selection", inr(sim["total"]), f"today {inr(base['total'])}", "Total night contribution.",
          "good" if sim["total"] >= 0 else "bad")
    T.kpi(c3, "Orders needed to break even", num(sim["breakeven_orders"]), f"scenario volume {num(sim['orders'])}",
          "Fixed bill ÷ margin before store cost.")
