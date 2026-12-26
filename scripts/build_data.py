"""raw CSVs -> cleaned tables used by the dashboard, notebooks and reports."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nightpulse import cleaning, config as C  # noqa: E402

raw = cleaning.load_raw()
orders, refunds, cancelled, audit, funnel, facts = cleaning.clean(raw)
P = C.PROCESSED
P.mkdir(parents=True, exist_ok=True)

keep = ["order_id", "customer_id", "store_id", "city", "ts_ist", "order_date", "week", "hour", "hour_band",
        "is_night", "since_launch", "experiment_group", "gmv", "discount", "delivery_fee", "promo_code",
        "promised_minutes", "delivered_minutes", "is_on_time", "refund_amount", "net_gmv", "net_revenue",
        "rider_cost", "packaging_cost", "store_cost", "contribution"]
orders[keep].to_parquet(P / "orders_clean.parquet", index=False, compression="zstd")
orders[keep].to_csv(P / "cleaned_orders.csv", index=False)
refunds.to_csv(P / "cleaned_refunds.csv", index=False)
cancelled[["order_id", "city", "ts_ist", "gmv"]].to_parquet(P / "cancelled.parquet", index=False)
audit.to_csv(P / "data_quality_report.csv", index=False)
funnel.to_csv(P / "cleaning_funnel.csv", index=False)
raw["experiment"].merge(raw["customers"], on="customer_id").to_parquet(P / "users.parquet", index=False, compression="zstd")
raw["stores"].to_csv(P / "stores.csv", index=False)
(P / "facts.json").write_text(json.dumps(facts, indent=2))
print(funnel.to_string(index=False))
print(audit[["issue", "rows_affected", "evidence"]].to_string(index=False))
