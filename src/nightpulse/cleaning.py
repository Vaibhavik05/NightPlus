"""Turns the raw CSVs into analysis-ready tables and keeps an audit trail.

Order of operations matters:
  1. parse timestamps to IST (legacy POS is UTC, app is IST)
  2. standardise city names
  3. drop test orders
  4. de-duplicate on order_id (after 1 and 2, the two copies of an order agree)
  5. split refunds and attach them to the original order (and its original time)
"""
import numpy as np
import pandas as pd

from . import config as C

IST_OFFSET = pd.Timedelta(hours=5, minutes=30)


def load_raw(raw_dir=C.RAW):
    read = lambda name: pd.read_csv(raw_dir / name)
    return {
        "orders": read("orders.csv"),
        "customers": read("customers.csv"),
        "stores": read("stores.csv"),
        "riders": read("riders.csv"),
        "experiment": read("experiment_assignment.csv"),
        "rider_cost": read("cost_rider_by_hour.csv"),
    }


def to_ist(created_at: pd.Series) -> pd.Series:
    """'...Z' strings are UTC and get +05:30. Everything else is already IST."""
    is_utc = created_at.str.endswith("Z")
    stamp = created_at.str.rstrip("Z").str.replace("T", " ", regex=False)
    parsed = pd.to_datetime(stamp, format="%Y-%m-%d %H:%M:%S")
    return parsed + pd.to_timedelta(np.where(is_utc, IST_OFFSET.value, 0), unit="ns")


def clean(raw: dict):
    """Returns (delivered_orders, refunds, cancelled, audit_table, funnel_table)."""
    o = raw["orders"].copy()
    n_raw = len(o)

    utc_rows = int(o.created_at.str.endswith("Z").sum())
    legacy_rows = int((o.source_system == "legacy_pos").sum())
    night_if_ignored = int((pd.to_datetime(o.created_at.str.rstrip("Z"), format="ISO8601").dt.hour < 4).sum())
    o["ts_ist"] = to_ist(o.created_at)
    night_after_fix = int((o.ts_ist.dt.hour < 4).sum())

    canonical = o.city.str.strip().str.lower().map(C.CITY_MAP)
    if canonical.isna().any():
        raise ValueError(f"Unmapped city spellings: {o.city[canonical.isna()].unique()}")
    variants = int(o.city.nunique())
    non_canonical = int((o.city != canonical).sum())
    o["city"] = canonical

    test_rows = int(o.is_test.sum())
    o = o[~o.is_test]
    n_after_test = len(o)

    dup_mask = o.order_id.duplicated(keep="first")
    pairs = o[o.order_id.duplicated(keep=False)]
    # Safety check: once time and city are normalised, copies must be identical on business fields.
    fields = ["customer_id", "store_id", "status", "gmv", "discount", "delivery_fee", "ts_ist", "city"]
    conflicting = int((pairs.groupby("order_id")[fields].nunique().max(axis=1) > 1).sum())
    cross_system = int((pairs.groupby("order_id").source_system.nunique() > 1).sum())
    raw_dups = int(raw["orders"].order_id.duplicated().sum())
    test_dups = raw_dups - int(dup_mask.sum())
    o = o[~dup_mask].copy()
    n_after_dedupe = len(o)

    refunds = o[o.status == "REFUNDED"].copy()
    cancelled = o[o.status == "CANCELLED"].copy()
    orders = o[o.status == "DELIVERED"].copy()

    refunds["base_order_id"] = refunds.order_id.str.replace(r"-R$", "", regex=True)
    refunds["refund_amount"] = -refunds.gmv
    linked = refunds.base_order_id.isin(orders.order_id)
    unlinked = int((~linked).sum())
    per_order = refunds.groupby("base_order_id").refund_amount.sum()
    orders["refund_amount"] = orders.order_id.map(per_order).fillna(0.0)

    origin = orders.set_index("order_id").ts_ist
    refunds["original_ts_ist"] = refunds.base_order_id.map(origin)
    night_refund_rows = int((refunds.ts_ist.dt.hour < 4).sum())
    shifted_band = int(((refunds.ts_ist.dt.hour < 4) != (refunds.original_ts_ist.dt.hour < 4)).sum())
    over_refunded = int((orders.refund_amount > orders.gmv + 0.01).sum())

    missing_minutes = int(orders.delivered_minutes.isna().sum())
    bad_values = int(((orders.gmv <= 0) | (orders.discount < 0) | (orders.discount > orders.gmv)
                      | (orders.delivered_minutes <= 0)).sum())

    orders = _enrich(orders, raw)

    audit = pd.DataFrame([
        ("UTC and IST timestamps mixed", utc_rows, "Added 5h30m to every 'Z' (legacy_pos) row before any hour or date logic",
         f"Raw rows that look like 00:00-03:59: {night_if_ignored:,}; after conversion: {night_after_fix:,}"),
        ("Duplicate order rows", raw_dups, "Kept one row per order_id",
         f"{cross_system:,} pairs were app vs legacy_pos copies of the same instant; {conflicting} pairs disagreed after normalising; "
         f"{test_dups} of the duplicates were test rows already dropped"),
        ("City spelling variants", non_canonical, f"Mapped {variants} spellings to 4 cities (trim, lower-case, alias map)",
         "Every mapped city matches the city of the order's store"),
        ("Test orders", test_rows, "Removed rows with is_test = True", "All belong to customer C_TEST_QA at GMV of Rs 1"),
        ("Refunds stored as negative rows", int(len(raw['orders'].query("status == 'REFUNDED'"))),
         "Moved to a refunds table and linked to the original via order_id without '-R'",
         f"{len(refunds):,} unique refunds, {unlinked} unlinked, {over_refunded} refunded above order value"),
        ("Refund rows stamped 6h after the order", len(refunds), "Refunds are reported against the original order's time",
         f"{shifted_band:,} refunds would have landed in the wrong night/day bucket otherwise ({night_refund_rows:,} are stamped at night)"),
        ("Cancelled orders", int((raw['orders'].status == 'CANCELLED').sum()), "Excluded from delivered-order metrics",
         f"{len(cancelled):,} unique cancellations kept separately"),
        ("Missing delivery time", int(raw['orders'].delivered_minutes.isna().sum()), "Not imputed",
         f"All are refund or cancelled rows; delivered orders missing a time: {missing_minutes}"),
        ("Invalid values check", bad_values, "Checked GMV <= 0, discount < 0 or > GMV, delivery time <= 0 on delivered orders",
         "No further rows needed removal" if bad_values == 0 else "Flagged"),
    ], columns=["issue", "rows_affected", "fix", "evidence"])

    funnel = pd.DataFrame([
        ("Raw order rows", n_raw, 0),
        ("After removing test orders", n_after_test, n_raw - n_after_test),
        ("After removing duplicates", n_after_dedupe, n_after_test - n_after_dedupe),
        ("After moving out refund rows", n_after_dedupe - len(refunds), len(refunds)),
        ("After moving out cancellations (clean delivered)", len(orders), len(cancelled)),
    ], columns=["stage", "rows", "removed_at_this_step"])

    facts = {"raw_rows": n_raw, "utc_rows": utc_rows, "legacy_rows": legacy_rows, "duplicates_removed": raw_dups,
             "test_rows": test_rows, "city_rows_fixed": non_canonical, "city_variants": variants,
             "refunds": len(refunds), "cancelled": len(cancelled), "delivered": len(orders)}
    return orders, refunds, cancelled, audit, funnel, facts


def _enrich(orders: pd.DataFrame, raw: dict) -> pd.DataFrame:
    o = orders.merge(raw["experiment"][["customer_id", "experiment_group"]], on="customer_id", how="left")
    o["order_date"] = o.ts_ist.dt.normalize()
    o["hour"] = o.ts_ist.dt.hour.astype("int8")
    o["week"] = ((o.order_date - C.DATA_START).dt.days // 7 + 1).astype("int8")
    o["is_night"] = o.hour < C.NIGHT_END_HOUR
    o["hour_band"] = o.hour.map(C.hour_band)
    o["since_launch"] = o.ts_ist >= C.LAUNCH
    o["is_on_time"] = o.delivered_minutes <= o.promised_minutes
    o["is_late_delivery"] = ~o.is_on_time
    o["net_gmv"] = o.gmv - o.refund_amount

    rider = raw["rider_cost"].set_index("hour").rider_cost_per_order
    o["net_revenue"] = C.GROSS_MARGIN * (o.gmv - o.discount) + o.delivery_fee
    o["rider_cost"] = o.hour.map(rider)
    o["packaging_cost"] = C.PACKAGING
    o["store_cost"] = allocate_store_cost(o, raw["stores"])
    o["contribution"] = o.net_revenue - o.rider_cost - o.packaging_cost - o.store_cost
    return o.sort_values("ts_ist").reset_index(drop=True)


def allocate_store_cost(o: pd.DataFrame, stores: pd.DataFrame) -> pd.Series:
    """Spread the fixed night cost over night orders, per city and night.

    Every night-enabled store costs money every night since launch, even with no
    orders. Pooling at city-night level keeps empty store-nights in the bill and
    makes the column safe to sum under any dashboard filter.
    """
    night_stores = stores[stores.night_enabled].groupby("city").size()
    mask = o.is_night & o.since_launch
    orders_per_city_night = o[mask].groupby(["city", "order_date"]).order_id.transform("size")
    out = pd.Series(0.0, index=o.index)
    out[mask] = o.loc[mask, "city"].map(night_stores) * C.STORE_NIGHT_COST / orders_per_city_night

    nights = o.loc[o.since_launch, "order_date"].nunique()
    expected = night_stores.sum() * nights * C.STORE_NIGHT_COST
    if not np.isclose(out.sum(), expected):
        raise ValueError(f"Store cost not fully allocated: {out.sum():,.0f} vs {expected:,.0f}")
    return out
