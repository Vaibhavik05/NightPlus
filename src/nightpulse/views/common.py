"""Shared page context so every page reads the same filtered data."""
from dataclasses import dataclass

import pandas as pd
import streamlit as st

from .. import experiment as E
from .. import metrics as M


@dataclass
class Data:
    orders: pd.DataFrame
    users: pd.DataFrame
    cancelled: pd.DataFrame
    stores: pd.DataFrame
    audit: pd.DataFrame
    funnel: pd.DataFrame
    facts: dict


def set_context(data, filters, df):
    st.session_state["_ctx"] = (data, filters, df)


def context():
    return st.session_state["_ctx"]


@st.cache_data(show_spinner="Running the experiment statistics…", max_entries=32)
def experiment_results(_orders, _users, cities, start, end, weeks, refund_mode):
    """Cached on the filters that matter. Hour band and group don't apply to a two-group night test."""
    f = M.Filters(start=start, end=end, cities=cities, weeks=weeks, refund_mode=refund_mode)
    orders = M.apply(_orders, f)
    users = _users[_users.city.isin(cities)]
    u = E.user_table(orders, users, start, end)
    if u.night_orders.sum() == 0 or u.experiment_group.nunique() < 2:
        return None
    # The pre-launch columns used for balance checks come from the unfiltered history.
    base = E.user_table(_orders[_orders.city.isin(cities)], users)
    u[["pre_orders", "pre_gmv"]] = base[["pre_orders", "pre_gmv"]]
    w = E.weekly(orders, users)
    return {"users": u, "readout": E.readout(u), "balance": E.balance(u), "weekly": w,
            "novelty": E.novelty(w), "cuped": E.cuped(u)}
