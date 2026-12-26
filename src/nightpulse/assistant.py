"""Ask NightPulse: match a question to an approved calculation. It never writes its own numbers."""
import re

import pandas as pd

from . import config as C
from . import experiment as E
from . import insights as I
from . import metrics as M
from .formatting import inr, inr2, num, pct

EXAMPLES = [
    "Which city has the worst night profitability?",
    "What is the difference between night and day AOV?",
    "Which hour has the highest contribution margin?",
    "Is free delivery increasing night orders?",
    "How much does night store operation cost?",
    "Which city should Zippto optimise first?",
    "What is the night repeat rate?",
    "What happens if rider cost increases by 10%?",
]


def _result(answer, definition, table=None):
    return {"answer": answer, "definition": definition, "table": table}


def answer(question: str, df: pd.DataFrame, orders, users, stores, f: M.Filters) -> dict:
    q = question.lower().strip()
    if df.empty:
        return _result("The current filters leave no orders, so there is nothing to calculate.", "")
    city = next((c for k, c in C.CITY_MAP.items() if re.search(rf"\b{k}\b", q)), None)
    if city:
        if city not in f.cities:
            return _result(f"{city} is switched off in the filters. Add it back and ask again.", "")
        df = df[df.city == city]
    scope = f" in {city}" if city else ""
    night, day = df[df.is_night & df.since_launch], df[~df.is_night]
    has = lambda *words: any(w in q for w in words)

    if has("rider") and has("increase", "rise", "up", "decrease", "fall", "drop", "%"):
        m = re.search(r"(\d+(?:\.\d+)?)\s*(%|percent)", q)
        if not m or night.empty:
            return _result("Tell me the percentage, for example: rider cost up 10%.", "")
        change = float(m.group(1)) / 100 * (-1 if has("decrease", "fall", "drop", "down", "lower", "cut") else 1)
        base, new = M.simulate_night(night, stores), M.simulate_night(night, stores, rider_change=change)
        return _result(f"Night margin{scope} moves from {inr2(base['margin_per_order'])} to {inr2(new['margin_per_order'])} per order "
                       f"if rider cost changes by {change:+.0%}, with demand unchanged.",
                       "Night rider cost ₹58 per order from the cost sheet, scaled by your percentage.")

    if has("free delivery", "experiment", "promo", "offer", "control"):
        u = E.user_table(orders, users[users.city.isin([city] if city else f.cities)], f.start, f.end)
        if u.night_orders.sum() == 0:
            return _result("There are no night orders in this date range, so the experiment can't be read.", "")
        r = E.readout(u, n_boot=1000)
        row = r.set_index("metric").loc["Night orders per assigned user"]
        cost = r.set_index("metric").loc["Night margin per assigned user (Rs)"]
        sig = "a statistically clear difference" if row.p_value < 0.05 else "not statistically clear"
        return _result(f"Yes on volume: {row.free_delivery:.3f} vs {row.control:.3f} night orders per user ({row.lift_pct:+.1f}%, {sig}). "
                       f"No on money: night margin per user is {inr2(cost.difference)} worse with free delivery. "
                       "Check the weekly chart on the Experiment page, because the lift changes over time."
                       if row.difference > 0 else f"No. The difference is {row.lift_pct:+.1f}% ({sig}).",
                       "Night orders divided by all assigned users, including users with none.",
                       r[["metric", "free_delivery", "control", "lift_pct", "p_value"]].round(4))

    if night.empty and has("night", "store", "profit", "margin", "repeat", "hour", "city"):
        return _result("There are no night orders in the current selection. Night service started on 28 Sep 2026.", "")

    if has("store") and has("cost", "expense", "spend", "much"):
        total = night.store_cost.sum()
        return _result(f"The night store cost{scope} in this selection is {inr(total)}, or {inr2(night.store_cost.mean())} per night order.",
                       "₹2,300 per night-enabled store per night, including nights with no orders, spread over that city-night's orders.")

    if has("optimise", "optimize", "first", "focus", "should", "recommend", "decision"):
        d = I.decisions(df)
        opt = d[d.verdict == "OPTIMISE"]
        lines = " ".join(f"{r.city}: {r.verdict}." for r in d.itertuples())
        first = (f"Start with {opt.iloc[0].city}: it is closest to break-even. " if len(opt) else
                 "No city is in the OPTIMISE bucket for this selection. ")
        return _result(first + lines, f"CONTINUE if margin ≥ 0; OPTIMISE if break-even needs ≤ {I.CLOSABLE_GAP}x today's volume; else RECONSIDER.",
                       d[["city", "verdict", "reason"]])

    if has("repeat", "come back", "loyal"):
        return _result(f"{pct(M.repeat_rate(night), 2)} of night customers{scope} placed two or more night orders "
                       f"({num(night.customer_id.nunique())} night customers).",
                       "Customers with 2+ night orders ÷ customers with at least 1, within the selection.")

    if has("hour"):
        t = M.by(df, "hour")[["hour", "orders", "margin", "variable_margin"]].round(2)
        if has("demand", "orders", "busiest", "volume", "peak"):
            pool = t[t.hour < 4] if has("night") else t
            r = pool.loc[pool.orders.idxmax()]
            return _result(f"{int(r.hour):02d}:00 has the most orders{scope}: {num(r.orders)}.", "Delivered orders by IST hour.", t)
        pool = t[t.hour < 4] if has("night") else t
        r = pool.loc[pool.margin.idxmin() if has("worst", "lowest", "least") else pool.margin.idxmax()]
        return _result(f"{int(r.hour):02d}:00 has the {'lowest' if has('worst', 'lowest', 'least') else 'highest'} contribution margin{scope}: "
                       f"{inr2(r.margin)} per order.", "Mean contribution per delivered order by IST hour.", t)

    if has("aov", "order value", "basket"):
        if night.empty or day.empty:
            return _result("I need both night and day orders. Widen the hour band filter.", "")
        a, b = night.gmv.mean(), day.gmv.mean()
        return _result(f"Night AOV{scope} is {inr2(a)} and day AOV is {inr2(b)}: night is {inr2(abs(a - b))} "
                       f"({abs(a / b - 1):.1%}) {'lower' if a < b else 'higher'}.", "AOV = average GMV of delivered orders.")

    if has("refund"):
        rate = lambda d: d.refund_amount.sum() / d.gmv.sum() * 100 if len(d) else float("nan")
        return _result(f"Refund rate{scope}: night {pct(rate(night), 2)}, day {pct(rate(day), 2)}.", "Refunded GMV ÷ GMV.")

    if has("on time", "on-time", "late", "delivery time"):
        rate = lambda d: d.is_on_time.mean() * 100 if len(d) else float("nan")
        return _result(f"On-time{scope}: night {pct(rate(night), 2)} (15-minute promise), day {pct(rate(day), 2)} (10-minute promise).",
                       "Delivered within promised minutes.")

    if has("profit", "margin", "losing", "loss", "money"):
        t = M.by(night, "city")[["city", "orders", "margin", "variable_margin"]].sort_values("margin").round(2)
        if has("city", "worst", "best") and not city:
            r = t.iloc[-1] if has("best", "highest", "most profitable") else t.iloc[0]
            label = "best" if has("best", "highest", "most profitable") else "worst"
            return _result(f"{r.city} has the {label} night margin: {inr2(r.margin)} per night order.",
                           "Contribution = 22% × (GMV − discount) + delivery fee − rider − ₹7 packaging − night store share.", t)
        extra = f" Day orders earn {inr2(day.contribution.mean())}." if len(day) else ""
        return _result(f"Night contribution{scope} is {inr2(night.contribution.mean())} per order, {inr(night.contribution.sum())} in total.{extra}",
                       "Contribution = 22% × (GMV − discount) + delivery fee − rider − ₹7 packaging − night store share.", t)

    if has("how many", "orders", "gmv", "revenue", "sales"):
        k = M.kpis(df)
        return _result(f"{num(k['orders'])} delivered orders{scope}, GMV {inr(k['gmv'])}, net GMV {inr(k['net_gmv'])}.",
                       "Delivered orders after cleaning; net GMV = GMV − linked refunds.")

    return _result("I can't answer that from the calculations I have. I cover margin, AOV, orders, GMV, repeat rate, refunds, "
                   "on-time %, hours, cities, store cost, the free-delivery test and rider-cost what-ifs.", "")
