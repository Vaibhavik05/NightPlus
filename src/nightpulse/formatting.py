"""One way to write money, counts and percentages everywhere."""
import math


def _missing(x):
    return x is None or (isinstance(x, float) and math.isnan(x))


def inr(x, compact=True, decimals=0):
    if _missing(x):
        return "n/a"
    sign, v = ("−" if x < 0 else ""), abs(x)
    if compact and v >= 1e7:
        return f"{sign}₹{v / 1e7:.2f} Cr"
    if compact and v >= 1e5:
        return f"{sign}₹{v / 1e5:.2f} L"
    return f"{sign}₹{v:,.{decimals}f}"


def inr2(x):
    return inr(x, compact=False, decimals=2)


def num(x):
    return "n/a" if _missing(x) else f"{x:,.0f}"


def pct(x, decimals=1):
    return "n/a" if _missing(x) else f"{x:.{decimals}f}%"
