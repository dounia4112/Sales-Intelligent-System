"""Print recommendations with customer and product names.

    python -m ml.show_recommendations            # first 5 customers
    python -m ml.show_recommendations 1003 1010  # chosen customers

Reads the exported Parquet files, so run etl/export_to_parquets.py after
ml.recommend to see the latest results.
"""

import sys
from pathlib import Path

import duckdb

DATA = Path(__file__).resolve().parents[1] / "data" / "processed"


def main(customer_ids: list[int]):
    where = f"WHERE r.customer_id IN ({', '.join(map(str, customer_ids))})" if customer_ids else ""
    limit = "" if customer_ids else "LIMIT 25"
    query = f"""
        SELECT r.customer_id, c.customer_name, c.segment, r.rank,
               p.product_name, p.category, ROUND(r.score, 3) AS score, r.reason
        FROM read_parquet('{(DATA / "fact_recommendations.parquet").as_posix()}') r
        JOIN read_parquet('{(DATA / "dim_product.parquet").as_posix()}') p USING (product_key)
        JOIN read_parquet('{(DATA / "dim_customer.parquet").as_posix()}') c USING (customer_id)
        {where}
        ORDER BY r.customer_id, r.rank
        {limit}
    """
    duckdb.sql(query).show(max_width=200, max_rows=500)


if __name__ == "__main__":
    main([int(a) for a in sys.argv[1:]])
