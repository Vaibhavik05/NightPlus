"""Plain-language findings written from the filtered numbers. Rules, not a language model."""
import pandas as pd

from . import config as C
from . import experiment as E
from . import metrics as M
from .formatting import inr, inr2, num, pct

# A night segment that needs at most this multiple of today's volume to break even is worth fixing.
CLOSABLE_GAP = 1.5


def classify(row) -> tuple:
    """(verdict, reason) for a night segment with margin, variable_margin and store_cost per order."""
    if row.margin >= 0:
        return "CONTINUE", f"Earns {inr2(row.margin)} per night order after the store is paid for."
    if row.variable_margin <= 0:
        return "RECONSIDER", f"Loses {inr2(-row.variable_margin)} per order even before the night store cost."
    gap = row.store_cost / row.variable_margin
    text = (f"{inr2(row.margin)} per order. Each order gives {inr2(row.variable_margin)} towards the store, "
            f"so break-even needs {gap:.2f}x today's order volume (or {1 - 1 / gap:.0%} less fixed cost).")
    return ("OPTIMISE" if gap <= CLOSABLE_GAP else "RECONSIDER"), text


def decisions(df: pd.DataFrame) -> pd.DataFrame:
    night = df[df.is_night & df.since_launch]
    if night.empty:
        return pd.DataFrame(columns=["city", "verdict", "reason", "margin"])
    rows = []
    for r in M.by(night, "city").itertuples():
        verdict, reason = classify(r)
        rows.append((r.city, verdict, reason, r.margin))
    return pd.DataFrame(rows, columns=["city", "verdict", "reason", "margin"]).sort_values("margin", ascending=False)


def generate(df: pd.DataFrame, orders: pd.DataFrame, users: pd.DataFrame, f: M.Filters) -> list:
    """List of dicts: category, tone (good|bad|warn|info), title, text, action."""
    out = []

    def add(category, tone, title, text, action):
        out.append(dict(category=category, tone=tone, title=title, text=text, action=action))

    if df.empty:
        return out
    night, day = df[df.is_night & df.since_launch], df[~df.is_night]

    if len(night):
        nk = M.kpis(night)
        loss = nk["margin"] < 0
        vs_day = f" Day orders in the same selection earn {inr2(day.contribution.mean())}." if len(day) else ""
        add("Profitability", "bad" if loss else "good",
            f"Night orders {'lose' if loss else 'make'} {inr2(abs(nk['margin']))} each",
            f"Across {num(nk['orders'])} night orders the total is {inr(nk['total_margin'])}.{vs_day} "
            f"Rider cost is {inr(night.rider_cost.mean())} at night and the store adds {inr2(night.store_cost.mean())} per order.",
            "Fix price and fixed cost before adding night capacity." if loss else "Protect this mix before expanding.")

        cities = M.by(night, "city").sort_values("margin")
        if len(cities) > 1:
            worst, best = cities.iloc[0], cities.iloc[-1]
            add("City performance", "warn", f"{worst.city} is the weakest night market",
                f"{worst.city} stands at {inr2(worst.margin)} per night order against {inr2(best.margin)} in {best.city}. "
                f"The gap is mostly fixed cost: {inr2(worst.store_cost)} of store cost per order versus {inr2(best.store_cost)}.",
                f"Test fewer night stores in {worst.city}, or pause it if volume cannot grow.")

        if f.cities and nk["customers"]:
            add("Customer behaviour", "info", f"{pct(nk['repeat'])} of night customers come back",
                f"{num(nk['customers'])} customers ordered at night and most placed two or more night orders. "
                "Repeat at night is strong, but it is not the same as new or extra daytime business.",
                "Treat loyalty as a reason to keep night service in dense areas, not as proof it pays.")

        add("Operations", "warn" if night.is_on_time.mean() < 0.9 else "good",
            f"Night on-time is {pct(night.is_on_time.mean() * 100)} against a 15-minute promise",
            (f"Day is {pct(day.is_on_time.mean() * 100)} against a tighter 10-minute promise, so the two are not like for like. " if len(day) else "")
            + f"Average night delivery takes {night.delivered_minutes.mean():.1f} minutes.",
            "Keep the 15-minute promise if stores are consolidated, and watch this number weekly.")

        refund_night = night.refund_amount.sum() / night.gmv.sum() * 100
        if len(day):
            refund_day = day.refund_amount.sum() / day.gmv.sum() * 100
            add("Operations", "warn" if refund_night > refund_day else "good",
                f"Night refund rate is {pct(refund_night, 2)} of GMV",
                f"Day is {pct(refund_day, 2)}. Refunds are linked to the hour of the original order, not the refund time.",
                "Review the top refund reasons on night shifts (the dataset does not record them).")

    u = E.user_table(orders, users[users.city.isin(f.cities)], f.start, f.end)
    if u.night_orders.sum() > 0:
        r = E.readout(u, n_boot=600).set_index("metric")
        freq = r.loc["Night orders per assigned user"]
        cost = r.loc["Night margin per assigned user (Rs)"]
        dayo = r.loc["Day orders per assigned user"]
        add("Promotion", "bad" if cost.difference < 0 else "good",
            f"Free delivery: {freq.lift_pct:+.1f}% night orders, {inr2(cost.difference)} margin per user",
            f"Day orders moved {dayo.lift_pct:+.1f}% (p = {dayo.p_value:.2f}), so there is no clear habit spill-over into daytime.",
            "End blanket free night delivery." if cost.difference < 0 else "Keep testing the offer.")
        nv = E.novelty(E.weekly(orders[orders.order_date.between(f.start, f.end) & orders.city.isin(f.cities)],
                                users[users.city.isin(f.cities)]))
        if nv:
            add("Promotion", "bad" if nv["fading"] else "info",
                "The free-delivery effect is fading" if nv["fading"] else "No clear fade in the free-delivery effect",
                f"Average lift was {nv['early']:+.1f}% in the first half of the period and {nv['late']:+.1f}% in the second.",
                "Do not plan around the launch-week response." if nv["fading"] else "Keep watching weekly.")
    return out
