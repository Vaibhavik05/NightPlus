"""CFO memo (1 page), report PDF, AI judgment PDF and static visuals, all from computed numbers."""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from reportlab.platypus import Image, PageBreak, Paragraph, Spacer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from nightpulse import config as C, experiment as E, forecast as F, insights as I, metrics as M  # noqa: E402
from nightpulse.formatting import inr, inr2, num, pct  # noqa: E402
from nightpulse.reporting import BODY, H1, H2, document, table  # noqa: E402
from run_sql import QUESTIONS, run  # noqa: E402

P, V = C.PROCESSED, C.ROOT / "visuals"
V.mkdir(exist_ok=True)
orders = pd.read_parquet(P / "orders_clean.parquet")
users = pd.read_parquet(P / "users.parquet")
stores = pd.read_csv(P / "stores.csv")
audit, funnel = pd.read_csv(P / "data_quality_report.csv"), pd.read_csv(P / "cleaning_funnel.csv")

df = M.apply(orders, M.Filters())
night, day = df[df.is_night], df[~df.is_night]
u = E.user_table(orders, users)
ro = E.readout(u, n_boot=4000).set_index("metric")
w = E.weekly(orders, users)
nv, bal, cp = E.novelty(w), E.balance(u), E.cuped(u)
city = M.by(night, "city").set_index("city")
_, fc, scores, best = F.run(orders)
freq, cost = ro.loc["Night orders per assigned user"], ro.loc["Night margin per assigned user (Rs)"]
dayo, conv = ro.loc["Day orders per assigned user"], ro.loc["Night conversion (% of assigned)"]
saved = -cost.difference * (u.experiment_group == "free_delivery").sum()
base = M.simulate_night(night, stores)
control_volume = len(night) and (u[u.experiment_group == "control"].night_orders.mean() * len(u) / len(night) - 1)
paid = M.simulate_night(night, stores, fee=25, volume_change=control_volume)
paid3 = M.simulate_night(night, stores, fee=25, stores_per_city=3, volume_change=control_volume)


def city_case(name, **kw):
    return M.simulate_night(night[night.city == name], stores, fee=25, volume_change=control_volume, **kw)["margin_per_order"]


# ---------- static visuals ----------
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False, "axes.spines.right": False, "font.size": 9})


def save(fig, name):
    fig.tight_layout()
    fig.savefig(V / f"{name}.png", dpi=170)
    plt.close(fig)


fig, ax = plt.subplots(figsize=(7, 2.7))
steps = M.waterfall(night)
running = 0
for i, (label, value) in enumerate(steps):
    total = i in (0, len(steps) - 1)
    bottom = 0 if total else running
    ax.bar(i, value, bottom=bottom, color="#4F7CF7" if total else ("#1F9D6B" if value > 0 else "#D9485F"))
    ax.annotate(f"{value:,.0f}", (i, max(bottom + value, bottom, 0) + 6), ha="center", fontsize=8)
    running = value if i == 0 else running + (0 if total else value)
ax.set_xticks(range(len(steps)), ["GMV", "Goods", "Discount", "Fee", "Rider", "Packaging", "Store", "Margin"][: len(steps)])
ax.axhline(0, color="#333", lw=0.8)
ax.set_title("Night order: from GMV to contribution (Rs per order)")
save(fig, "night_waterfall")

fig, ax = plt.subplots(figsize=(7, 2.5))
ax.errorbar(w.week, w.lift_pct, yerr=[w.lift_pct - w.lift_low, w.lift_high - w.lift_pct], marker="o", color="#6D3FD9", capsize=3)
ax.axhline(0, color="#333", lw=0.8, ls=":")
ax.set_title("Free-delivery lift in night orders per user, by week (95% interval)")
ax.set_xlabel("Week")
ax.set_ylabel("%")
save(fig, "weekly_lift")

fig, ax = plt.subplots(figsize=(7, 2.4))
hm = M.by(df, ["city", "hour"]).pivot(index="city", columns="hour", values="margin")
lim = abs(hm.values).max()
im = ax.imshow(hm.values, cmap="RdYlGn", vmin=-lim, vmax=lim, aspect="auto")
ax.set_xticks(range(len(hm.columns)), [f"{h:02d}" for h in hm.columns], fontsize=7)
ax.set_yticks(range(len(hm.index)), hm.index)
ax.set_title("Contribution per order, city x hour (Rs)")
fig.colorbar(im, ax=ax)
save(fig, "city_hour_heatmap")

# ---------- CFO memo ----------
gap = ", ".join(f"{c} {inr2(city.margin[c])}" for c in city.sort_values("margin", ascending=False).index)
memo = [
    Paragraph("Zippto midnight delivery: CFO decision memo", H1),
    Paragraph(f"NightPulse · Data: 3 Aug to 22 Nov 2026; night launched 28 Sep · All figures are contribution margin per delivered order", BODY),
    Paragraph("Decision", H2),
    Paragraph(f"<b>Do not scale midnight delivery in its current form, and do not shut it all down.</b> End blanket free night delivery now. "
              f"In Bengaluru and Mumbai, keep nights open and pilot 3 night stores instead of 4. In Gurugram and Hyderabad, run a four-week "
              f"test with 2 night stores and the normal ₹25 fee; pause nights there if they are still losing money at the end.", BODY),
    Paragraph("Evidence", H2),
    Paragraph(f"<b>1. Nights lose money.</b> Night earns {inr2(night.contribution.mean())} per order against {inr2(day.contribution.mean())} by day: "
              f"{inr(night.contribution.sum())} over eight weeks. Each night order covers rider and packaging with "
              f"{inr2(base['variable_per_order'])} to spare, but the store costs {inr2(base['fixed_per_order'])} per order. By city: {gap}.", BODY),
    Paragraph(f"<b>2. Free delivery buys a fading bump.</b> Night orders per user rose {freq.lift_pct:+.1f}% (p = {freq.p_value:.3f}), but the weekly "
              f"lift fell from {w.lift_pct.iloc[0]:+.0f}% in week 1 to about zero ({w.lift_pct.iloc[-1]:+.1f}%) by week 8. It did not bring more people in "
              f"(conversion {conv.difference:+.2f} points, p = {conv.p_value:.2f}). It cost about {inr(saved)} of night margin in eight weeks.", BODY),
    Paragraph(f"<b>3. No daytime habit yet.</b> {pct(M.repeat_rate(night))} of night customers order at night again, yet free delivery moved day "
              f"orders only {dayo.lift_pct:+.1f}% (95% CI {dayo.ci_low / dayo.control:+.1%} to {dayo.ci_high / dayo.control:+.1%}). "
              f"Night users also ordered no more often than others before launch or by day after it.", BODY),
    Paragraph("What the fixes are worth (estimates, not promises)", H2),
    table([["Night margin per order", "All", "Bengaluru", "Mumbai", "Gurugram", "Hyderabad"],
           ["Today", inr2(base["margin_per_order"]), *[inr2(city.margin[c]) for c in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]]],
           ["Rs 25 fee for everyone", inr2(paid["margin_per_order"]), *[inr2(city_case(c)) for c in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]]],
           ["Fee + 3 night stores", inr2(paid3["margin_per_order"]), *[inr2(city_case(c, stores_per_city=3)) for c in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]]],
           ["Fee + 2 night stores", inr2(M.simulate_night(night, stores, fee=25, stores_per_city=2, volume_change=control_volume)["margin_per_order"]),
            *[inr2(city_case(c, stores_per_city=2)) for c in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]]]],
          [130, 65, 70, 60, 70, 70]),
    Paragraph(f"Assumes night orders fall {-control_volume:.0%} without free delivery and that remaining stores absorb the orders.", BODY),
    Paragraph("Risks", H2),
    Paragraph("Eight weeks is short, so loyalty value may take longer to show. Fewer stores means longer rides and could break the 15-minute promise "
              f"(today {pct(night.is_on_time.mean() * 100)} on time). Night refunds already run at {pct(night.refund_amount.sum() / night.gmv.sum() * 100, 2)} "
              f"of GMV against {pct(day.refund_amount.sum() / day.gmv.sum() * 100, 2)} by day. Deducting refunds in full would take night margin to "
              f"{inr2((night.contribution - night.refund_amount).mean())}. The cost sheet is an input we have not audited.", BODY),
    Paragraph("How we will judge it in four weeks", H2),
    Paragraph("Contribution per night order at or above ₹0 in each city; on-time at least 80%; night refund rate no higher than today; "
              "night repeat rate within 3 points of today. Keep a small randomised holdout on the fee so the answer stays causal.", BODY),
]
C.REPORTS.mkdir(exist_ok=True)
memo_pdf = document(memo)
(C.REPORTS / "cfo_memo.pdf").write_bytes(memo_pdf)

# ---------- report ----------
_, sql = run()


def answers():
    g = lambda i: sql[f"q{i}"][1]
    two = lambda t, col, fmt: f"Night {fmt(t[col].iloc[0])} · Day {fmt(t[col].iloc[1])}"
    q12 = g(12).set_index("experiment_group")
    return [
        num(g(1).iloc[0, 0]), "; ".join(f"{r['rank']}. {r.city} {inr(r.net_gmv, compact=False)}" for _, r in g(2).iterrows()),
        pct(g(3).iloc[0, 0], 2), two(g(4), "aov", inr2), two(g(5), "on_time_pct", lambda v: pct(v, 2)),
        two(g(6), "contribution_per_order", inr2), f"{g(7).city.iloc[0]} ({inr2(g(7).night_contribution_per_order.iloc[0])})",
        pct(g(8).night_repeat_rate_pct.iloc[0], 2), two(g(9), "refund_rate_pct", lambda v: pct(v, 2)),
        num(g(10).iloc[0, 0]), num(g(11).iloc[0, 0]),
        f"Free {q12.night_orders_per_user['free_delivery']:.4f} · Control {q12.night_orders_per_user['control']:.4f} · "
        f"lift {q12.lift_pct['free_delivery']:+.2f}%",
    ]


ans = answers()
pic = lambda name, h: Image(str(V / f"{name}.png"), width=500, height=500 * h)
report = memo + [PageBreak(),
    Paragraph("1. Data quality", H1),
    table([["Issue", "Rows", "Fix"], *[[r.issue, num(r.rows_affected), f"{r.fix}. {r.evidence}."] for r in audit.itertuples()]], [120, 50, 340]),
    Paragraph("Before and after", H2),
    table([["Stage", "Rows", "Removed"], *[[r.stage, num(r.rows), num(r.removed_at_this_step)] for r in funnel.itertuples()]], [270, 90, 90]),
    PageBreak(),
    Paragraph("2. Unit economics", H1),
    Paragraph("Net revenue = 22% × (GMV − discount) + delivery fee. Contribution = net revenue − rider cost by hour − ₹7 packaging − night store cost. "
              "The store cost is ₹2,300 × 16 night-enabled stores × 56 nights = ₹20,60,800, pooled by city and night and spread over that "
              "city-night's orders, so nights or stores with no orders are still paid for.", BODY),
    pic("night_waterfall", 2.7 / 7), pic("city_hour_heatmap", 2.4 / 7),
    table([["Hour band", "Orders", "Net revenue", "Rider", "Packaging", "Store", "Contribution"],
           *[[r.hour_band, num(r.orders), inr2(r.net_revenue), inr2(r.rider_cost), inr2(r.packaging_cost), inr2(r.store_cost), inr2(r.margin)]
             for r in M.by(df, "hour_band").set_index("hour_band").loc[C.HOUR_BANDS].reset_index().itertuples()]]),
    PageBreak(),
    Paragraph("3. The 12 questions", H1),
    Paragraph("Queries are in sql/business_questions.sql and reports/answer_table.md. An automated test checks that SQL and Python agree.", BODY),
    table([["#", "Question", "Answer"], *[[i, q, a] for i, (q, a) in enumerate(zip(QUESTIONS, ans), 1)]], [30, 195, 285]),
    PageBreak(),
    Paragraph("4. Free delivery experiment", H1),
    Paragraph(f"Balance: the largest standardised mean difference across city, signup age and pre-launch ordering is {bal.smd.abs().max():.3f} "
              f"(limit 0.10). Days since signup differs with p = {bal.p_value.min():.3f}, which is real but tiny at this sample size.", BODY),
    table([["Metric", "Free", "Control", "Difference (95% CI)", "p"],
           *[[m, f"{r.free_delivery:.3f}", f"{r.control:.3f}", f"{r.difference:+.3f} ({r.ci_low:+.3f} to {r.ci_high:+.3f})",
              "<0.001" if r.p_value < 0.001 else f"{r.p_value:.3f}"] for m, r in ro.iterrows()]], [165, 55, 55, 165, 50]),
    pic("weekly_lift", 2.5 / 7),
    Paragraph(f"Novelty: lift averaged {nv['early']:+.1f}% in weeks 9-12 and {nv['late']:+.1f}% in weeks 13-16; trend {nv['slope']:+.1f} points "
              f"a week (p = {nv['p_value']:.3f}). CUPED adjustment with pre-launch orders gives {cp['lift_pct']:+.1f}%.", BODY),
    Paragraph("<b>Could it be wrong?</b> Both groups share riders and stores, so they may interfere with each other. We do not know who noticed "
              "the offer. Only one fee change was tested. Eight weeks cannot show lifetime value. With ten metrics, p-values near 0.02 are "
              "suggestive after a Bonferroni correction; the margin results are far beyond that.", BODY),
    PageBreak(),
    Paragraph("5. Bonus work", H1),
    Paragraph(f"<b>Night-to-day.</b> Night users and other users placed about the same number of orders before launch and by day after it "
              f"(table below). This is observational; the randomised comparison above is the causal check.", BODY),
    table([["Segment", "Users", "Before launch, per week", "Day orders after launch, per week"],
           *[[r.segment, num(r.users), f"{r.pre_per_week:.3f}", f"{r.post_day_per_week:.3f}"] for r in E.spillover(u).itertuples()]]),
    Paragraph(f"<b>Four-week forecast.</b> {best} had the lowest error on a 14-day hold-out "
              f"({scores.holdout_mape_pct.iloc[0]:.1f}% MAPE). Forecast for 23 Nov to 20 Dec: {num(fc.forecast.sum())} night orders.", BODY),
    table([["Week starting", "Forecast", "Low", "High"],
           *[[f"{g.date.iloc[0]:%d %b}", num(g.forecast.sum()), num(g.low.sum()), num(g.high.sum())] for _, g in fc.groupby(fc.index // 7)]]),
    Paragraph("Weekly low and high are sums of daily limits, so they are wider than a true weekly interval.", BODY),
    Paragraph("<b>Ask NightPulse.</b> A rule-based question box in the dashboard that answers only from approved calculations.", BODY),
]
(C.REPORTS / "final_report.pdf").write_bytes(document(report))
print("\n".join(f"Q{i}: {a}" for i, a in enumerate(ans, 1)))
print(scores.round(2).to_string(index=False), "\nforecast", fc.forecast.sum(), "control vol", control_volume,
      "\npaid", paid["margin_per_order"], paid3["margin_per_order"], "saved", saved)
