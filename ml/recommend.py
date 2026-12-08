"""Train, evaluate and publish product recommendations.

    python -m ml.recommend

1. Reads sales, products and customers from the marts schema.
2. Checks whether purchases show any pattern at all, tunes the blend weights
   on early time windows (keeping them only if they clearly beat the
   defaults), then compares every model with random and popularity
   baselines on the most recent window, which tuning never saw.
3. Refits on all history and writes top-5 products for every customer to
   marts.fact_recommendations, and the backtest scores to
   marts.fact_rec_backtest. Both are picked up by etl/export_to_parquets.py.
4. Saves a summary to reports/recommender_metrics.json.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd

from ml.evaluate import (
    HOLDOUT_FOLDS,
    TUNING_FOLDS,
    backtest,
    choose_weights,
    purchase_structure_test,
    random_baseline,
    summarise,
)
from ml.recommender import HybridRecommender, Weights

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "warehouse" / "warehouse.duckdb"
REPORT_PATH = ROOT / "reports" / "recommender_metrics.json"
TOP_K = 5
MODEL_VERSION = "hybrid-v1"


def load_data(con):
    customers = con.execute("SELECT customer_id, customer_name, segment, region FROM marts.dim_customer").df()
    products = con.execute(
        "SELECT product_key, product_name, category, subcategory, brand, unit_price FROM marts.dim_product"
    ).df()
    # Only lines with a known product and a real (non-test) customer.
    sales = con.execute("""
        SELECT s.customer_id, s.product_key, s.order_id, s.order_date,
               s.quantity, s.unit_price, s.cost
        FROM marts.fact_sales s
        JOIN marts.dim_customer c USING (customer_id)
        JOIN marts.dim_product p USING (product_key)
    """).df()
    return sales, products, customers


def evaluate_models(sales, products, customers, decision: dict):
    """Backtest the tuned hybrid against baselines on tuning and holdout folds."""
    candidates = {
        "global_popularity (baseline)": lambda: HybridRecommender(
            weights=Weights(0, 0, 1, 0), segment_popularity=False
        ),
        "segment_popularity": lambda: HybridRecommender(weights=Weights(0, 0, 1, 0)),
        "co_purchase_only": lambda: HybridRecommender(weights=Weights(1, 0, 0, 0)),
        "content_only": lambda: HybridRecommender(weights=Weights(0, 1, 0, 0)),
        "hybrid_default": lambda: HybridRecommender(),
        "hybrid_tuned": lambda: HybridRecommender(weights=Weights(**decision["tuned_weights"])),
    }
    rows = []
    for split_name, folds in (("tuning", TUNING_FOLDS), ("holdout", HOLDOUT_FOLDS)):
        rnd = random_baseline(sales, products, customers, folds, TOP_K)
        rows.append({"model": "random (chance level)", "split": split_name, "segment": "all", **rnd})
    for name, make in candidates.items():
        for split_name, folds in (("tuning", TUNING_FOLDS), ("holdout", HOLDOUT_FOLDS)):
            per_user = backtest(make, sales, products, customers, folds, TOP_K)
            rows.append({"model": name, "split": split_name, "segment": "all", **summarise(per_user, len(products))})
            for returning, part in per_user.groupby("returning"):
                rows.append(
                    {
                        "model": name,
                        "split": split_name,
                        "segment": "returning" if returning else "new",
                        **summarise(part, len(products)),
                    }
                )
    return pd.DataFrame(rows)


def main():
    con = duckdb.connect(str(DB_PATH))
    sales, products, customers = load_data(con)
    print(f"{len(sales)} order lines, {sales.customer_id.nunique()} buying customers, "
          f"{len(products)} products")

    structure = purchase_structure_test(sales, products)
    print("Purchase-pattern check (p < 0.05 means customers favour similar products):")
    for col, r in structure.items():
        print(f"  {col:<12} same-{col} share {r['observed_same_share']:.3f} vs chance "
              f"{r['chance_same_share']:.3f}  p={r['p_value']:.2f}")
    if all(r["p_value"] >= 0.05 for r in structure.values()):
        print("  WARNING: no detectable purchase pattern; expect results near chance level.")

    weights, decision, _ = choose_weights(sales, products, customers)
    print(f"Tuned weights {decision['tuned_weights']}: NDCG gain over defaults "
          f"{decision['ndcg_gain_vs_default']:+.4f}, 90% interval {decision['gain_90pct_interval']} "
          f"-> using {decision['kept']} weights {weights.as_dict()}")

    scores = evaluate_models(sales, products, customers, decision)
    overall = scores[scores["segment"] == "all"].drop(columns="segment")
    print(overall.to_string(index=False))

    # Final model on all history, for every customer in the master (cold start included).
    model = HybridRecommender(weights=weights).fit(sales, products, customers)
    recs = model.recommend(customers["customer_id"].tolist(), k=TOP_K)
    generated_at = datetime.now(timezone.utc).replace(microsecond=0)
    recs["model_version"] = MODEL_VERSION
    recs["generated_at"] = generated_at
    recs["anchor_product_key"] = recs["anchor_product_key"].astype("Int64")
    scores["model_version"] = MODEL_VERSION
    scores["generated_at"] = generated_at

    con.execute("CREATE SCHEMA IF NOT EXISTS marts")
    con.register("recs_df", recs)
    con.register("scores_df", scores)
    con.execute("CREATE OR REPLACE TABLE marts.fact_recommendations AS SELECT * FROM recs_df")
    con.execute("CREATE OR REPLACE TABLE marts.fact_rec_backtest AS SELECT * FROM scores_df")
    con.close()

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "model_version": MODEL_VERSION,
        "generated_at": generated_at.isoformat(),
        "top_k": TOP_K,
        "tuning_folds": TUNING_FOLDS,
        "holdout_folds": HOLDOUT_FOLDS,
        "weights_used": weights.as_dict(),
        "weight_selection": decision,
        "purchase_structure_test": structure,
        "scores": scores.drop(columns=["model_version", "generated_at"]).to_dict(orient="records"),
        "reason_mix": recs["reason_code"].value_counts().to_dict(),
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2))
    print(f"Wrote {len(recs)} recommendations for {recs.customer_id.nunique()} customers.")


if __name__ == "__main__":
    main()
