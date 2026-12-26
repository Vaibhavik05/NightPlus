"""Four-week night-order forecast. Simple models, compared on a hold-out before one is picked."""
import warnings

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

HOLDOUT, HORIZON = 14, 28


def daily_night(orders: pd.DataFrame) -> pd.Series:
    n = orders[orders.is_night & orders.since_launch]
    s = n.groupby("order_date").size()
    return s.reindex(pd.date_range(s.index.min(), s.index.max()), fill_value=0).astype(float)


def _naive(train, h):
    pred = np.resize(train.values[-7:], h)
    sd = np.std(train.values[7:] - train.values[:-7], ddof=1)
    step = np.sqrt(np.arange(h) // 7 + 1)
    return pred, pred - 1.96 * sd * step, pred + 1.96 * sd * step


def _smoothing(train, h):
    fit = ExponentialSmoothing(train, trend="add", damped_trend=True, seasonal="add", seasonal_periods=7).fit()
    pred = fit.forecast(h).values
    sd = np.std(fit.resid, ddof=1)
    step = np.sqrt(1 + np.arange(h) / 14)
    return pred, pred - 1.96 * sd * step, pred + 1.96 * sd * step


def _sarima(train, h):
    fit = SARIMAX(train, order=(1, 0, 0), seasonal_order=(1, 0, 0, 7), trend="c").fit(disp=False)
    f = fit.get_forecast(h)
    ci = f.conf_int(alpha=0.05)
    return f.predicted_mean.values, ci.iloc[:, 0].values, ci.iloc[:, 1].values


MODELS = {"Seasonal naive (baseline)": _naive, "Holt-Winters (damped)": _smoothing, "SARIMA (1,0,0)(1,0,0)7": _sarima}


def run(orders: pd.DataFrame):
    """Returns (history, forecast_frame, scores, best_model_name) or None if history is too short."""
    y = daily_night(orders)
    if len(y) < HOLDOUT + 21 or y.mean() < 5:
        return None
    y.index.freq = "D"
    train, test = y[:-HOLDOUT], y[-HOLDOUT:]
    scores = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for name, model in MODELS.items():
            pred = model(train, HOLDOUT)[0]
            err = np.abs(pred - test.values)
            scores.append((name, err.mean(), (err / test.values.clip(1)).mean() * 100))
        scores = pd.DataFrame(scores, columns=["model", "holdout_mae", "holdout_mape_pct"]).sort_values("holdout_mae")
        best = scores.model.iloc[0]
        pred, low, high = MODELS[best](y, HORIZON)
    idx = pd.date_range(y.index[-1] + pd.Timedelta(days=1), periods=HORIZON)
    fc = pd.DataFrame({"date": idx, "forecast": pred.clip(0), "low": low.clip(0), "high": high.clip(0)})
    return y, fc, scores.reset_index(drop=True), best
