"""Build the recommendations page from the exported Parquet files.

    python dashboard/build_recommendations.py

Reads data/processed/*.parquet and reports/recommender_metrics.json, and
writes dashboard/html/recommendations.html from the template next to this
file, with the data embedded so the page needs no server.
Run it after ml.recommend and etl/export_to_parquets.py.
"""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
TEMPLATE = Path(__file__).with_name("recommendations.template.html")
OUT = ROOT / "dashboard" / "html" / "recommendations.html"
REPORT = ROOT / "reports" / "recommender_metrics.json"
PLACEHOLDER = "/*__DATA__*/null"


def build() -> dict:
    customers = pd.read_parquet(DATA / "dim_customer.parquet")
    products = pd.read_parquet(DATA / "dim_product.parquet")
    sales = pd.read_parquet(DATA / "fact_sales.parquet")
    recs = pd.read_parquet(DATA / "fact_recommendations.parquet")
    backtest = pd.read_parquet(DATA / "fact_rec_backtest.parquet")
    report = json.loads(REPORT.read_text()) if REPORT.exists() else {}

    sales = sales[sales["product_key"].notna()].copy()
    sales["net"] = sales["line_total"] * (1 - sales["discount"])

    history = {}
    for cid, g in sales.sort_values("order_date", ascending=False).groupby("customer_id", sort=False):
        history[str(cid)] = [
            [str(r.order_date)[:10], int(r.product_key), int(r.quantity), round(float(r.net), 2), r.order_id]
            for r in g.itertuples()
        ]

    rec_rows = {}
    for cid, g in recs.sort_values(["customer_id", "rank"]).groupby("customer_id"):
        rec_rows[str(cid)] = [
            {
                "p": int(r.product_key),
                "score": round(float(r.score), 4),
                "s": [round(float(r.cooc_score), 4), round(float(r.content_score), 4),
                      round(float(r.popularity_score), 4), round(float(r.margin_score), 4)],
                "code": r.reason_code,
                "why": r.reason,
            }
            for r in g.itertuples()
        ]

    holdout = backtest[(backtest["split"] == "holdout") & (backtest["segment"] == "all")]
    scores = {
        r.model: {"customers": int(r.customers), "hit": float(r.hit), "ndcg": float(r.ndcg)}
        for r in holdout.itertuples()
    }

    return {
        "customers": {
            str(r.customer_id): [r.customer_name, r.segment, r.region, r.account_manager, r.payment_terms]
            for r in customers.itertuples()
        },
        "products": {
            str(r.product_key): [r.product_name, r.category, r.subcategory, r.brand, float(r.unit_price)]
            for r in products.itertuples()
        },
        "history": history,
        "recs": rec_rows,
        "scores": scores,
        "weights": report.get("weights_used", {}),
        "in_use": "hybrid_tuned" if report.get("weight_selection", {}).get("kept") == "tuned" else "hybrid_default",
        "pattern": {k: v["p_value"] for k, v in report.get("purchase_structure_test", {}).items()},
        "holdout": report.get("holdout_folds", []),
        "generated": str(recs["generated_at"].max())[:10],
        "model": str(recs["model_version"].iloc[0]),
    }


def main():
    data = build()
    template = TEMPLATE.read_text(encoding="utf-8")
    if PLACEHOLDER not in template:
        raise SystemExit(f"{TEMPLATE.name} has no {PLACEHOLDER} placeholder")
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    OUT.write_text(template.replace(PLACEHOLDER, payload), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(data['recs'])} customers, {OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
