"""Free delivery vs control. The unit of analysis is the assigned user, never the order."""
import numpy as np
import pandas as pd
from scipy import stats

from . import config as C

T, K = "free_delivery", "control"


def user_table(orders: pd.DataFrame, users: pd.DataFrame, start=C.LAUNCH, end=pd.Timestamp("2026-11-22")) -> pd.DataFrame:
    """One row per assigned user, zeros included."""
    u = users.set_index("customer_id")[["experiment_group", "city", "signup_date"]].copy()
    post = orders[orders.since_launch & orders.order_date.between(start, end)]
    pre = orders[~orders.since_launch]
    night, day = post[post.is_night], post[~post.is_night]
    cols = {
        "night_orders": night.groupby("customer_id").size(),
        "day_orders": day.groupby("customer_id").size(),
        "all_orders": post.groupby("customer_id").size(),
        "night_gmv": night.groupby("customer_id").gmv.sum(),
        "night_margin": night.groupby("customer_id").contribution.sum(),
        "day_margin": day.groupby("customer_id").contribution.sum(),
        "night_variable": night.assign(v=night.contribution + night.store_cost).groupby("customer_id").v.sum(),
        "fees": post.groupby("customer_id").delivery_fee.sum(),
        "pre_orders": pre.groupby("customer_id").size(),
        "pre_gmv": pre.groupby("customer_id").gmv.sum(),
    }
    for name, series in cols.items():
        u[name] = series.reindex(u.index).fillna(0)
    u["converted"] = (u.night_orders > 0).astype(int)
    u["repeat"] = (u.night_orders >= 2).astype(int)
    u["total_margin"] = u.night_margin + u.day_margin
    u["variable_margin"] = u.night_variable + u.day_margin
    u["signup_days"] = (C.LAUNCH - pd.to_datetime(u.signup_date)).dt.days
    return u


def balance(u: pd.DataFrame) -> pd.DataFrame:
    """Standardised mean differences on things fixed before assignment. |SMD| < 0.1 is balanced."""
    features = {f"City: {c}": (u.city == c).astype(float) for c in C.CITIES}
    features.update({"Days since signup": u.signup_days, "Pre-launch orders": u.pre_orders, "Pre-launch GMV (Rs)": u.pre_gmv})
    rows = []
    for name, x in features.items():
        a, b = x[u.experiment_group == T], x[u.experiment_group == K]
        sd = np.sqrt((a.var() + b.var()) / 2)
        rows.append((name, a.mean(), b.mean(), (a.mean() - b.mean()) / sd if sd else 0.0,
                     stats.ttest_ind(a, b, equal_var=False).pvalue))
    return pd.DataFrame(rows, columns=["feature", "free_delivery", "control", "smd", "p_value"])


def _boot_ci(a, b, n=4000, seed=7):
    """95% bootstrap CI for mean(a) - mean(b), resampling users (normal approx of the bootstrap)."""
    rng = np.random.default_rng(seed)

    def means(x):
        # Poisson bootstrap: fast, resamples users without building index matrices.
        out = np.empty(n)
        for i in range(0, n, 200):
            w = rng.poisson(1.0, size=(min(200, n - i), len(x)))
            out[i:i + len(w)] = (w @ x) / w.sum(1)
        return out

    d = means(np.asarray(a, float)) - means(np.asarray(b, float))
    return np.percentile(d, [2.5, 97.5])


def _ratio_boot_ci(num_a, den_a, num_b, den_b, n=4000, seed=11):
    """CI for a per-order ratio (AOV, margin per order) with users as the resampling unit."""
    rng = np.random.default_rng(seed)

    def ratios(num, den):
        out = np.empty(n)
        for i in range(0, n, 200):
            w = rng.poisson(1.0, size=(min(200, n - i), len(num)))
            out[i:i + len(w)] = (w @ num) / (w @ den)
        return out

    d = ratios(np.asarray(num_a, float), np.asarray(den_a, float)) - ratios(np.asarray(num_b, float), np.asarray(den_b, float))
    return np.percentile(d, [2.5, 97.5])


def readout(u: pd.DataFrame, n_boot=1500) -> pd.DataFrame:
    a, b = u[u.experiment_group == T], u[u.experiment_group == K]
    rows = []

    def add(metric, unit, va, vb, ci, p, test):
        rows.append((metric, unit, va, vb, va - vb, (va / vb - 1) * 100 if vb > 0 else np.nan, ci[0], ci[1], p, test))

    table = [[a.converted.sum(), len(a) - a.converted.sum()], [b.converted.sum(), len(b) - b.converted.sum()]]
    add("Night conversion (% of assigned)", "%", a.converted.mean() * 100, b.converted.mean() * 100,
        _boot_ci(a.converted * 100, b.converted * 100, n_boot), stats.chi2_contingency(table)[1], "Chi-square")
    for metric, col, unit in [
        ("Night orders per assigned user", "night_orders", "n"), ("Day orders per assigned user", "day_orders", "n"),
        ("All orders per assigned user", "all_orders", "n"), ("Night repeat (% of assigned with 2+)", "repeat", "%"),
    ]:
        k = 100 if unit == "%" else 1
        add(metric, unit, a[col].mean() * k, b[col].mean() * k, _boot_ci(a[col] * k, b[col] * k, n_boot),
            stats.mannwhitneyu(a[col], b[col]).pvalue, "Mann-Whitney U")
    for metric, num in [("Night AOV (Rs)", "night_gmv"), ("Night margin per night order (Rs)", "night_margin")]:
        ci = _ratio_boot_ci(a[num], a.night_orders, b[num], b.night_orders, n_boot)
        va, vb = a[num].sum() / a.night_orders.sum(), b[num].sum() / b.night_orders.sum()
        se = (ci[1] - ci[0]) / 3.92
        add(metric, "Rs", va, vb, ci, 2 * stats.norm.sf(abs(va - vb) / se), "User bootstrap")
    for metric, col in [("Night margin per assigned user (Rs)", "night_margin"),
                        ("Total margin per assigned user (Rs)", "total_margin"),
                        ("Total margin per user before fixed store cost (Rs)", "variable_margin")]:
        add(metric, "Rs", a[col].mean(), b[col].mean(), _boot_ci(a[col], b[col], n_boot),
            stats.ttest_ind(a[col], b[col], equal_var=False).pvalue, "Welch t + bootstrap")
    out = pd.DataFrame(rows, columns=["metric", "unit", "free_delivery", "control", "difference", "lift_pct",
                                      "ci_low", "ci_high", "p_value", "test"])
    out.loc[out.control <= 0, "lift_pct"] = np.nan
    return out


def weekly(orders: pd.DataFrame, users: pd.DataFrame) -> pd.DataFrame:
    """Night orders per assigned user, week by week since launch, with a 95% CI on the gap."""
    sizes = users.experiment_group.value_counts()
    night = orders[orders.since_launch & orders.is_night]
    per_user = night.groupby(["week", "experiment_group", "customer_id"]).size()
    rows = []
    for week, x in per_user.groupby(level=0):
        s = {}
        for g in (T, K):
            v = x.xs((week, g))
            mean = v.sum() / sizes[g]
            var = (v ** 2).sum() / sizes[g] - mean ** 2
            s[g] = (mean, var / sizes[g], len(v))
        diff = s[T][0] - s[K][0]
        se = np.sqrt(s[T][1] + s[K][1])
        rows.append((int(week), int(week) - 8, s[T][0], s[K][0], diff / s[K][0] * 100,
                     (diff - 1.96 * se) / s[K][0] * 100, (diff + 1.96 * se) / s[K][0] * 100,
                     s[T][2] / sizes[T] * 100, s[K][2] / sizes[K] * 100))
    return pd.DataFrame(rows, columns=["week", "week_since_launch", "free_delivery", "control", "lift_pct",
                                       "lift_low", "lift_high", "active_pct_free", "active_pct_control"])


def novelty(w: pd.DataFrame) -> dict:
    if len(w) < 4:
        return {}
    fit = stats.linregress(w.week_since_launch, w.lift_pct)
    half = len(w) // 2
    early, late = w.lift_pct.head(half).mean(), w.lift_pct.tail(half).mean()
    fading = fit.slope < 0 and fit.pvalue < 0.05
    return {"slope": fit.slope, "p_value": fit.pvalue, "early": early, "late": late, "fading": fading}


def cuped(u: pd.DataFrame, metric="night_orders") -> dict:
    """Variance reduction with pre-launch orders: a robustness check on the headline lift."""
    theta = np.cov(u.pre_orders, u[metric])[0, 1] / u.pre_orders.var()
    adj = u[metric] - theta * (u.pre_orders - u.pre_orders.mean())
    a, b = adj[u.experiment_group == T], adj[u.experiment_group == K]
    se = np.sqrt(a.var() / len(a) + b.var() / len(b))
    d = a.mean() - b.mean()
    return {"difference": d, "lift_pct": d / b.mean() * 100, "ci_low": d - 1.96 * se, "ci_high": d + 1.96 * se}


def spillover(u: pd.DataFrame) -> pd.DataFrame:
    """Observational: night customers vs others, before and after launch."""
    g = u.groupby(np.where(u.converted == 1, "Ordered at night", "Never ordered at night"))
    days_pre, days_post = 56, 56
    out = g.agg(users=("converted", "size"), pre_orders=("pre_orders", "mean"), post_day_orders=("day_orders", "mean")).reset_index(names="segment")
    out["pre_per_week"] = out.pre_orders / (days_pre / 7)
    out["post_day_per_week"] = out.post_day_orders / (days_post / 7)
    return out
