"""Copy the data the web app needs into backend/data.

    python -m backend.export_data

Render builds the app from the Git repository, and data/ is git-ignored, so
the app ships its own slim copy of the marts: only the columns the API reads,
without customer emails, phone numbers or street addresses. Run it after
etl/export_to_parquets.py and ml.recommend, then commit backend/data.
"""

import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "processed"
OUT = Path(__file__).resolve().parent / "data"
REPORT = ROOT / "reports" / "recommender_metrics.json"

COLUMNS = {
    "dim_customer": ["customer_id", "customer_name", "segment", "region", "city", "account_manager",
                     "payment_terms", "credit_limit", "primary_contact"],
    "dim_product": ["product_key", "product_name", "category", "subcategory", "brand", "unit_price", "supplier"],
    "fact_sales": ["order_id", "product_key", "customer_id", "order_date", "quantity", "cost", "discount", "line_total"],
    "fact_sales_targets": ["date", "target_revenue"],
    "fact_order_process": ["order_id", "order_date", "customer_id", "ship_date", "delivery_date",
                           "invoice_date", "payment_date"],
    "dim_campaign": ["campaign_key", "campaign_name", "channel", "start_date", "end_date", "budget"],
    "fact_campaign_spend": ["campaign_key", "date", "impressions", "clicks", "spend"],
    "fact_promotion_coverage": ["campaign_key", "product_key"],
    "fact_inventory": ["product_key", "date", "units"],
    "fact_recommendations": ["customer_id", "rank", "product_key", "score", "reason_code", "reason",
                             "model_version", "generated_at"],
    "fact_rec_backtest": ["model", "split", "segment", "customers", "hit", "ndcg"],
}


def main():
    OUT.mkdir(exist_ok=True)
    for name, cols in COLUMNS.items():
        df = pd.read_parquet(SRC / f"{name}.parquet", columns=cols)
        df.to_parquet(OUT / f"{name}.parquet", index=False)
        print(f"{name}: {len(df)} rows")
    if REPORT.exists():
        shutil.copy(REPORT, OUT / "recommender_metrics.json")
        print("recommender_metrics.json copied")


if __name__ == "__main__":
    main()
