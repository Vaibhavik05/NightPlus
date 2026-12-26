"""Every number on screen, in the exports and in the chat comes from these functions."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import config as C

REFUND_MODES = {
    "Cost-sheet definition": 0.0,
    "Deduct lost margin on refunds (22%)": C.GROSS_MARGIN,
    "Deduct full refunded amount": 1.0,
}


@dataclass(frozen=True)
class Filters:
    start: pd.Timestamp = C.LAUNCH
    end: pd.Timestamp = pd.Timestamp("2026-11-22")
    cities: tuple = tuple(C.CITIES)
    weeks: tuple = ()                    # empty = every week in the date range
    bands: tuple = tuple(C.HOUR_BANDS)
    groups: tuple = tuple(C.GROUP_LABELS)
    refund_mode: str = "Cost-sheet definition"


def apply(orders: pd.DataFrame, f: Filters, dates=True) -> pd.DataFrame:
    m = orders.city.isin(f.cities) & orders.hour_band.isin(f.bands) & orders.experiment_group.isin(f.groups)
    if dates:
        m &= orders.order_date.between(f.start, f.end)
        if f.weeks:
            m &= orders.week.isin(f.weeks)
    out = orders[m]
    share = REFUND_MODES[f.refund_mode]
    if share:
        out = out.assign(contribution=out.contribution - share * out.refund_amount)
    return out


def previous_period(orders: pd.DataFrame, f: Filters):
    """Same-length window just before the selection, or None if the data can't support it."""
    if f.weeks:
        return None
    days = (f.end - f.start).days + 1
    start = f.start - pd.Timedelta(days=days)
    if start < C.DATA_START:
        return None
    prev = Filters(start, f.start - pd.Timedelta(days=1), f.cities, (), f.bands, f.groups, f.refund_mode)
    out = apply(orders, prev)
    return out if len(out) else None


def repeat_rate(df: pd.DataFrame) -> float:
    if df.empty:
        return np.nan
    n = df.customer_id.value_counts()
    return float((n >= 2).mean() * 100)


def kpis(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"orders": 0}
    gmv = df.gmv.sum()
    return {
        "orders": len(df), "gmv": gmv, "net_gmv": df.net_gmv.sum(), "aov": df.gmv.mean(),
        "margin": df.contribution.mean(), "total_margin": df.contribution.sum(),
        "on_time": df.is_on_time.mean() * 100, "repeat": repeat_rate(df),
        "refund_rate": df.refund_amount.sum() / gmv * 100 if gmv else np.nan,
        "customers": df.customer_id.nunique(), "night_share": df.is_night.mean() * 100,
    }


def by(df: pd.DataFrame, keys) -> pd.DataFrame:
    """Grouped KPI table. `keys` is a column name or list of names."""
    if df.empty:
        return pd.DataFrame()
    g = df.groupby(keys, observed=True)
    out = g.agg(orders=("order_id", "size"), gmv=("gmv", "sum"), net_gmv=("net_gmv", "sum"), aov=("gmv", "mean"),
                net_revenue=("net_revenue", "mean"), rider_cost=("rider_cost", "mean"),
                packaging_cost=("packaging_cost", "mean"), store_cost=("store_cost", "mean"),
                margin=("contribution", "mean"), total_margin=("contribution", "sum"),
                on_time=("is_on_time", "mean"), refunds=("refund_amount", "sum"),
                delivery_minutes=("delivered_minutes", "mean"), customers=("customer_id", "nunique")).reset_index()
    out["on_time"] *= 100
    out["refund_rate"] = out.refunds / out.gmv * 100
    out["variable_margin"] = out.margin + out.store_cost
    return out


def waterfall(df: pd.DataFrame) -> list:
    """Per-order bridge from GMV to contribution margin. Steps add up exactly."""
    if df.empty:
        return []
    gmv, disc = df.gmv.mean(), df.discount.mean()
    gm = C.GROSS_MARGIN
    refund = df.net_revenue.mean() - df.rider_cost.mean() - df.packaging_cost.mean() - df.store_cost.mean() - df.contribution.mean()
    steps = [
        ("GMV", gmv), ("Cost of goods (78%)", -(1 - gm) * gmv), ("Discounts (net of goods share)", -gm * disc),
        ("Delivery fee", df.delivery_fee.mean()), ("Rider", -df.rider_cost.mean()),
        ("Packaging", -df.packaging_cost.mean()), ("Night store", -df.store_cost.mean()),
    ]
    if refund > 1e-9:
        steps.append(("Refunds", -refund))
    steps.append(("Contribution", df.contribution.mean()))
    return steps


def city_hour_matrix(df: pd.DataFrame) -> pd.DataFrame:
    return by(df, ["city", "hour"])


def decision(margin: float, variable_margin: float) -> str:
    if margin >= 0:
        return "CONTINUE"
    return "OPTIMISE" if variable_margin > 0 else "RECONSIDER"


def night_store_economics(df: pd.DataFrame, stores: pd.DataFrame) -> pd.DataFrame:
    """Per night-store view: does each store's own night volume pay for its fixed cost?"""
    night = df[df.is_night & df.since_launch]
    if night.empty:
        return pd.DataFrame()
    nights = night.order_date.nunique()
    g = night.groupby(["city", "store_id"]).agg(orders=("order_id", "size"), contribution=("contribution", "sum"),
                                                 store_cost=("store_cost", "sum")).reset_index()
    g["variable_per_order"] = (g.contribution + g.store_cost) / g.orders
    g["orders_per_night"] = g.orders / nights
    g["breakeven_orders_per_night"] = np.where(g.variable_per_order > 0, C.STORE_NIGHT_COST / g.variable_per_order, np.nan)
    g["own_margin_per_order"] = g.variable_per_order - C.STORE_NIGHT_COST / g.orders_per_night
    return g


def simulate_night(df: pd.DataFrame, stores: pd.DataFrame, fee=None, rider_change=0.0, store_cost=C.STORE_NIGHT_COST,
                   stores_per_city=None, volume_change=0.0, aov_change=0.0) -> dict:
    """What-if on the night business. `df` should hold night orders since launch.

    Assumes orders re-route to the remaining stores when stores_per_city is cut.
    `volume_change` is the user's own demand assumption; it is not predicted.
    """
    night = df[df.is_night & df.since_launch]
    if night.empty:
        return {}
    orders = len(night) * (1 + volume_change)
    goods = C.GROSS_MARGIN * (night.gmv.mean() * (1 + aov_change) - night.discount.mean())
    fee_value = night.delivery_fee.mean() if fee is None else fee
    variable = goods + fee_value - night.rider_cost.mean() * (1 + rider_change) - night.packaging_cost.mean()
    current_stores = stores[stores.night_enabled].groupby("city").size()
    count = current_stores if stores_per_city is None else current_stores.clip(upper=stores_per_city)
    # Share of the fixed bill carried by the filtered slice, so the baseline matches the dashboard.
    base_fixed = night.store_cost.sum()
    fixed = base_fixed * (store_cost / C.STORE_NIGHT_COST) * (count.sum() / current_stores.sum())
    total = variable * orders - fixed
    return {"orders": orders, "variable_per_order": variable, "fixed_per_order": fixed / orders,
            "margin_per_order": total / orders, "total": total,
            "breakeven_orders": fixed / variable if variable > 0 else np.nan}
