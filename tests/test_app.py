"""Run with:  pytest -q"""
import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from nightpulse import assistant, config as C, experiment as E, insights as I, metrics as M, reporting  # noqa: E402

P = C.PROCESSED
ORDERS = pd.read_parquet(P / "orders_clean.parquet")
USERS = pd.read_parquet(P / "users.parquet")
STORES = pd.read_csv(P / "stores.csv")


def split(df):
    return df[df.is_night & df.since_launch], df[~df.is_night]


@pytest.mark.skipif(not (C.RAW / "orders.csv").exists(), reason="raw data not downloaded")
def test_sql_and_python_agree():
    from run_sql import run
    _, r = run()
    q = {k: v[1] for k, v in r.items()}
    df = M.apply(ORDERS, M.Filters())
    night, day = split(df)
    assert q["q1"].iloc[0, 0] == len(ORDERS) == 316981
    city = df.groupby("city").net_gmv.sum()
    for row in q["q2"].itertuples():
        assert city[row.city] == pytest.approx(row.net_gmv, abs=0.02)
    assert q["q3"].iloc[0, 0] == pytest.approx(df.is_night.mean() * 100, abs=0.005)
    for key, col in [("q4", "gmv"), ("q6", "contribution")]:
        assert list(q[key].iloc[:, 1]) == pytest.approx([night[col].mean(), day[col].mean()], abs=0.005)
    assert list(q["q5"].on_time_pct) == pytest.approx([night.is_on_time.mean() * 100, day.is_on_time.mean() * 100], abs=0.005)
    assert q["q7"].city.iloc[0] == night.groupby("city").contribution.mean().idxmin()
    assert q["q8"].night_repeat_rate_pct.iloc[0] == pytest.approx(M.repeat_rate(night), abs=0.005)
    assert list(q["q9"].refund_rate_pct) == pytest.approx(
        [d.refund_amount.sum() / d.gmv.sum() * 100 for d in (night, day)], abs=0.005)
    u = E.user_table(ORDERS, USERS)
    per_user = u.groupby("experiment_group").night_orders.mean()
    for row in q["q12"].itertuples():
        assert row.night_orders_per_user == pytest.approx(per_user[row.experiment_group], abs=0.0001)


def test_store_cost_includes_every_store_night():
    night = ORDERS[ORDERS.is_night & ORDERS.since_launch]
    assert night.store_cost.sum() == pytest.approx(16 * 56 * 2300)
    assert ORDERS[~ORDERS.is_night].store_cost.sum() == 0


def test_every_filter_combination():
    cities = [("Bengaluru",), ("Gurugram", "Mumbai"), tuple(C.CITIES)]
    periods = [(C.LAUNCH, ORDERS.order_date.max()), (C.DATA_START, C.LAUNCH - pd.Timedelta(days=1)), (C.DATA_START, ORDERS.order_date.max())]
    bands = [(b,) for b in C.HOUR_BANDS] + [tuple(C.HOUR_BANDS)]
    groups = [("free_delivery",), ("control",), tuple(C.GROUP_LABELS)]
    weeks = [(), (9,), (1, 16)]
    for c, (s, e), b, g, w, mode in itertools.product(cities, periods, bands, groups, weeks, M.REFUND_MODES):
        f = M.Filters(s, e, c, w, b, g, mode)
        df = M.apply(ORDERS, f)
        if df.empty:
            assert M.kpis(df) == {"orders": 0}
            continue
        assert df.city.isin(c).all() and df.hour_band.isin(b).all() and df.experiment_group.isin(g).all()
        steps = M.waterfall(df)
        assert sum(v for _, v in steps[:-1]) == pytest.approx(steps[-1][1], abs=1e-6)
        assert M.by(df, "city").orders.sum() == len(df)


def test_assistant_insights_and_exports():
    df = M.apply(ORDERS, M.Filters())
    for q in assistant.EXAMPLES + ["refund rate in Hyderabad", "on time", "how many orders", "weather tomorrow"]:
        assert assistant.answer(q, df, ORDERS, USERS, STORES, M.Filters())["answer"]
    empty = df.iloc[:0]
    assert "no orders" in assistant.answer("aov", empty, ORDERS, USERS, STORES, M.Filters())["answer"]
    assert I.generate(df, ORDERS, USERS, M.Filters())
    assert reporting.performance_pdf(df, M.Filters()).startswith(b"%PDF")
    assert reporting.performance_pdf(empty, M.Filters()).startswith(b"%PDF")
    assert f"{len(df):,}" in reporting.cfo_summary(df, M.Filters())


PAGES = ["overview", "night_day", "cities", "economics", "customers", "experiment", "forecast", "quality", "intelligence", "ask"]
SCENARIOS = {
    "default": {},
    "one_city_free": {"cities": ["Hyderabad"], "groups": ["free_delivery"]},
    "night_only": {"bands": ["Night"]},
    "day_only": {"bands": ["Morning"]},
    "before_launch": {"period": "Before launch (8 weeks)"},
    "one_week": {"weeks": [12]},
    "impossible": {"period": "Before launch (8 weeks)", "weeks": [16]},
    "nothing_selected": {"cities": [], "bands": [], "groups": []},
}


@pytest.mark.parametrize("page", PAGES)
@pytest.mark.parametrize("scenario", SCENARIOS)
def test_pages_render(page, scenario):
    """Every page, under awkward filter states, renders without an exception."""
    script = f"""
import runpy, streamlit as st
import streamlit as _s
_orig = _s.navigation
def nav(pages, **kw):
    class P:
        def run(self):
            from nightpulse.views import performance, people, system
            for m in (performance, people, system):
                if hasattr(m, "{page}"):
                    return getattr(m, "{page}")()
    return P()
_s.navigation = nav
try:
    runpy.run_path(r"{ROOT / 'app.py'}", run_name="__main__")
finally:
    _s.navigation = _orig
"""
    at = AppTest.from_string(script, default_timeout=180)
    for k, v in SCENARIOS[scenario].items():
        at.session_state[k] = v
    at.run()
    assert not at.exception, [e.value for e in at.exception]
