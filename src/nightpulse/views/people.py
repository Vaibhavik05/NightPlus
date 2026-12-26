"""Customer intelligence and the free-delivery experiment."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from .. import config as C
from .. import experiment as E
from .. import metrics as M
from .. import theme as T
from ..formatting import inr, inr2, num, pct
from .common import context, experiment_results


def _cohorts(night: pd.DataFrame) -> pd.DataFrame:
    """% of each first-night-order week cohort ordering at night again k weeks later."""
    first = night.groupby("customer_id").week.min()
    active = night[["customer_id", "week"]].drop_duplicates()
    active["cohort"] = active.customer_id.map(first).astype(int)
    active["offset"] = active.week.astype(int) - active.cohort
    size = first.value_counts().sort_index()
    piv = active.groupby(["cohort", "offset"]).size().unstack()
    last = int(night.week.max())
    for c in piv.index:  # weeks that have happened but had nobody are 0, future weeks stay blank
        piv.loc[c, [o for o in piv.columns if c + o <= last]] = piv.loc[c, [o for o in piv.columns if c + o <= last]].fillna(0)
    out = piv.div(size, axis=0) * 100
    out.index = [f"Week {c} (n={size[c]:,})" for c in out.index]
    return out


def customers():
    data, f, df = context()
    if df.empty:
        return T.empty()
    night, day = df[df.is_night], df[~df.is_night]
    n = night.customer_id.value_counts()
    day_ids = set(day.customer_id)
    also_day = np.mean([i in day_ids for i in n.index]) * 100 if len(n) and len(day_ids) else np.nan
    cols = st.columns(4)
    T.kpi(cols[0], "Night customers", num(len(n)), "at least one night order", "Unique customers with a night order in this selection.")
    T.kpi(cols[1], "Night repeat rate", pct(M.repeat_rate(night)), "placed 2 or more", "Among night customers only.")
    T.kpi(cols[2], "One-time night customers", num((n == 1).sum()), f"{num((n >= 2).sum())} came back", "Exactly one night order.")
    T.kpi(cols[3], "Night customers who also order by day", pct(also_day), "in the same selection", "Overlap, not cause and effect.")

    a, b = st.columns(2)
    for col, series, title, color, key in [(a, n, "Night orders per night customer", T.NIGHT, "cu_fn"),
                                           (b, df.customer_id.value_counts(), "All orders per customer", T.SOFT, "cu_fa")]:
        if len(series):
            freq = series.clip(upper=10).value_counts().sort_index()
            labels = [str(i) if i < 10 else "10+" for i in freq.index]
            fig = go.Figure(go.Bar(x=labels, y=freq.values, marker_color=color, hovertemplate="%{x} orders: %{y:,} customers<extra></extra>"))
            T.chart(T.style(fig, title, x="Orders", y="Customers"), pd.DataFrame({"orders": labels, "customers": freq.values}), key, col)
    if len(n):
        T.read(f"The typical night customer places {n.median():.0f} night orders in this window, so night demand comes from a small, loyal group.")

    w = df.groupby(["week", "is_night"]).customer_id.nunique().reset_index(name="customers")
    fig = go.Figure()
    for is_night, name, color in [(False, "Day", T.DAY), (True, "Night", T.NIGHT)]:
        s = w[w.is_night == is_night]
        if len(s):
            fig.add_scatter(x=s.week, y=s.customers, name=name, mode="lines+markers", line=dict(color=color, width=2), marker=dict(size=8))
    T.style(fig, "Active customers per week", x="Week", y="Customers")
    fig.update_yaxes(rangemode="tozero")
    T.chart(fig, w.assign(is_night=w.is_night.map({True: "Night", False: "Day"})).rename(columns={"is_night": "period"}), "cu_week")

    night_post = night[night.since_launch]
    if night_post.week.nunique() > 1:
        c = _cohorts(night_post)
        fig = go.Figure(go.Heatmap(z=c.values, x=[f"+{o}" for o in c.columns], y=c.index, colorscale=[[0, "#1F2740"], [1, T.NIGHT]],
                                   xgap=2, ygap=2, texttemplate="%{z:.0f}", colorbar=dict(title="%"),
                                   hovertemplate="%{y}, %{x} weeks later: %{z:.1f}%<extra></extra>"))
        fig.update_yaxes(autorange="reversed")
        T.chart(T.style(fig, "Night retention by first-order week (% ordering at night again)", 400, x="Weeks after first night order"),
                c.round(1).reset_index(names="cohort"), "cu_cohort")
        T.read("Read across a row to see how many of a week's new night customers keep coming back at night. "
               "Later cohorts are smaller and made of less frequent users, so compare them with care.")

    st.subheader("Does night ordering build a daytime habit?")
    u = E.user_table(data.orders[data.orders.city.isin(f.cities)], data.users[data.users.city.isin(f.cities)])
    s = E.spillover(u)
    fig = go.Figure()
    fig.add_bar(name="Before launch (all orders)", x=s.segment, y=s.pre_per_week, marker_color=T.SOFT)
    fig.add_bar(name="After launch (day orders)", x=s.segment, y=s.post_day_per_week, marker_color=T.DAY)
    fig.update_layout(barmode="group", bargroupgap=0.05)
    T.chart(T.style(fig, "Orders per user per week, night users versus everyone else", y="Orders per user per week"), s.round(3), "cu_spill")
    r = experiment_results(data.orders, data.users, f.cities, C.LAUNCH, data.orders.order_date.max(), (), "Cost-sheet definition")
    if r:
        d = r["readout"].set_index("metric").loc["Day orders per assigned user"]
        rate = s.set_index("segment").post_day_per_week
        T.card("warn", "CAUSAL CHECK FROM THE EXPERIMENT",
               "No measurable daytime habit effect" if d.p_value >= 0.05 else "Day orders moved: check the size",
               f"After launch, night users placed {rate.get('Ordered at night', float('nan')):.2f} day orders a week and everyone else "
               f"{rate.get('Never ordered at night', float('nan')):.2f}. That comparison is observational. The randomised test is stronger: free delivery raised night orders but day orders moved only {d.lift_pct:+.1f}% "
               f"(95% CI {d.ci_low / d.control:+.1%} to {d.ci_high / d.control:+.1%}, p = {d.p_value:.2f}).")
    st.caption("This section always uses the full 8 weeks before and after launch, filtered by city only, so the two sides stay comparable.")


def experiment():
    data, f, _ = context()
    st.caption("Compares both assigned groups on the city, date and week filters. Hour band and group filters don't apply here, "
               "because the test is about night orders and needs both groups. Every assigned user counts, including those with no orders.")
    r = experiment_results(data.orders, data.users, f.cities, max(f.start, C.LAUNCH), f.end, f.weeks, f.refund_mode)
    if not r:
        return T.empty("The experiment started on 28 September 2026 and this selection has no night orders after that date.")
    u, ro, bal, w, nv, cp = r["users"], r["readout"], r["balance"], r["weekly"], r["novelty"], r["cuped"]
    m = ro.set_index("metric")
    freq, cost = m.loc["Night orders per assigned user"], m.loc["Night margin per assigned user (Rs)"]
    sizes = u.experiment_group.value_counts()
    cols = st.columns(4)
    T.kpi(cols[0], "Assigned users", num(len(u)), f"Free {num(sizes['free_delivery'])} · Control {num(sizes['control'])}", "All users in the assignment file.")
    T.kpi(cols[1], "Lift in night orders / user", f"{freq.lift_pct:+.1f}%", f"{freq.free_delivery:.3f} vs {freq.control:.3f} · p = {freq.p_value:.3f}",
          "Night orders ÷ assigned users.", "good" if freq.lift_pct > 0 else "bad")
    T.kpi(cols[2], "Night margin / assigned user", inr2(cost.difference), f"{inr2(cost.free_delivery)} vs {inr2(cost.control)}",
          "Difference between groups after all night costs.", "good" if cost.difference > 0 else "bad")
    saved = -cost.difference * sizes["free_delivery"]
    T.kpi(cols[3], "Cost of the offer in this period", inr(saved), "night margin given up by the free group",
          "Per-user margin gap × users who had free delivery.", "bad" if saved > 0 else "good")

    T.card("bad" if cost.difference < 0 else "good", "VERDICT",
           "More orders, less money" if freq.lift_pct > 0 and cost.difference < 0 else "Read the numbers below",
           "Statistical significance says the extra orders are unlikely to be chance. Business significance asks whether they were worth it. "
           f"Here each assigned user produced {freq.difference:+.3f} extra night orders and {inr2(cost.difference)} of night margin.")

    st.subheader("Treatment versus control")
    show = ro.rename(columns={"metric": "Metric", "free_delivery": "Free delivery", "control": "Control", "difference": "Difference",
                              "lift_pct": "Lift %", "ci_low": "95% CI low", "ci_high": "95% CI high", "p_value": "p-value", "test": "Test"}).drop(columns="unit")
    st.dataframe(show, hide_index=True, width="stretch",
                 column_config={c: st.column_config.NumberColumn(format="%.3f") for c in ["Free delivery", "Control", "Difference", "95% CI low", "95% CI high", "p-value"]}
                 | {"Lift %": st.column_config.NumberColumn(format="%.1f")})
    st.caption(f"Confidence intervals are for the difference (free minus control), bootstrapped by user. With {len(ro)} metrics, treat p-values "
               f"above {0.05 / len(ro):.4f} as suggestive (Bonferroni). Robustness check using pre-launch orders (CUPED): "
               f"lift {cp['lift_pct']:+.1f}%, difference CI {cp['ci_low']:.3f} to {cp['ci_high']:.3f}.")

    a, b = st.columns(2)
    fig = go.Figure()
    for col_name, name, color in [("free_delivery", "Free delivery", T.NIGHT), ("control", "Control", T.DAY)]:
        fig.add_scatter(x=w.week, y=w[col_name], name=name, mode="lines+markers", line=dict(color=color, width=2), marker=dict(size=8))
    T.style(fig, "Night orders per assigned user, by week", x="Week", y="Orders per user")
    fig.update_yaxes(rangemode="tozero")
    T.chart(fig, w.round(4), "ex_week", a)
    fig = go.Figure(go.Scatter(x=w.week, y=w.lift_pct, mode="lines+markers", line=dict(color=T.NIGHT, width=2), marker=dict(size=8),
                               error_y=dict(type="data", symmetric=False, array=w.lift_high - w.lift_pct,
                                            arrayminus=w.lift_pct - w.lift_low, color=T.MUTED, thickness=1.5),
                               hovertemplate="Week %{x}: %{y:+.1f}%<extra></extra>"))
    fig.add_hline(y=0, line_dash="dot", line_color=T.MUTED)
    T.chart(T.style(fig, "Weekly lift with 95% interval (novelty check)", x="Week", y="Lift %"), key="ex_lift", where=b)
    if nv:
        T.read(f"Lift averaged {nv['early']:+.1f}% in the first half and {nv['late']:+.1f}% in the second "
               f"(trend {nv['slope']:+.1f} points a week, p = {nv['p_value']:.3f}). "
               + ("This looks like a novelty effect." if nv["fading"] else "No clear downward trend in this selection."))
    else:
        st.caption("Novelty analysis needs at least four weeks.")

    st.subheader("Was the randomisation fair?")
    ok = bal.smd.abs().max() < 0.1
    T.card("good" if ok else "warn", "BALANCE CHECK", "Groups are balanced" if ok else "Some imbalance: read results with care",
           f"Largest standardised mean difference is {bal.smd.abs().max():.3f}; the usual limit is 0.10. "
           "With this many users a tiny gap can still have a small p-value, so SMD is the better guide.")
    st.dataframe(bal.rename(columns={"feature": "Feature", "free_delivery": "Free delivery", "control": "Control", "smd": "SMD", "p_value": "p-value"}).round(4),
                 hide_index=True, width="stretch")

    with st.expander("Could this result be wrong?"):
        st.markdown(
            "- **Short window.** Eight weeks. The fade may settle above zero or return with reminders.\n"
            "- **Interference.** Both groups share riders and stores, so more free-group orders could slow control deliveries.\n"
            "- **Awareness.** The data doesn't show whether users knew about the offer.\n"
            "- **Margin, not lifetime value.** Retention beyond eight weeks could repay some cost; nothing here shows it yet.\n"
            "- **Price response.** Only ₹0 was tested against the normal fee. Other fee levels are untested.")
