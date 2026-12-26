"""Paths, business definitions and cost assumptions in one place."""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
ASSETS = ROOT / "assets"

DATASET_URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip"
LAUNCH = pd.Timestamp("2026-09-28")      # IST
DATA_START = pd.Timestamp("2026-08-03")  # Monday of week 1
NIGHT_END_HOUR = 4                       # night = 00:00 to 03:59 IST

CITIES = ["Bengaluru", "Gurugram", "Hyderabad", "Mumbai"]
CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}
HOUR_BANDS = ["Night", "Morning", "Afternoon", "Evening"]
GROUP_LABELS = {"free_delivery": "Free Delivery", "control": "Control"}

_cost = json.loads((RAW / "cost_sheet.json").read_text()) if (RAW / "cost_sheet.json").exists() else {}
GROSS_MARGIN = _cost.get("gross_margin_on_goods", 0.22)
PACKAGING = _cost.get("packaging_cost_per_order", 7.0)
STORE_NIGHT_COST = _cost.get("night_store_cost_per_store_per_night_inr", 2300.0)


def hour_band(hour: int) -> str:
    if hour < 4:
        return "Night"
    if hour < 12:
        return "Morning"
    if hour < 18:
        return "Afternoon"
    return "Evening"
