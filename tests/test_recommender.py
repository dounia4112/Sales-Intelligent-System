import numpy as np
import pandas as pd
import pytest

from ml.evaluate import purchase_structure_test, split, user_metrics
from ml.recommender import HybridRecommender, Weights

PRODUCTS = pd.DataFrame(
    {
        "product_key": [1, 2, 3, 4, 5, 6],
        "product_name": ["P1", "P2", "P3", "P4", "P5", "P6"],
        "category": ["A", "A", "A", "B", "B", "B"],
        "subcategory": ["a1", "a1", "a2", "b1", "b1", "b2"],
        "brand": ["x", "y", "x", "y", "z", "z"],
        "unit_price": [10.0, 20.0, 30.0, 40.0, 50.0, 60.0],
    }
)
CUSTOMERS = pd.DataFrame({"customer_id": [101, 102, 103, 104, 105], "segment": ["SMB", "SMB", "SMB", "Enterprise", "SMB"]})


def lines(pairs, date="2026-01-15"):
    return pd.DataFrame(
        {
            "customer_id": [c for c, _ in pairs],
            "product_key": [p for _, p in pairs],
            "order_date": pd.to_datetime(date),
            "quantity": 1,
            "unit_price": 10.0,
            "cost": 6.0,
        }
    )


INTERACTIONS = lines([(101, 1), (101, 2), (102, 1), (102, 2), (103, 1), (104, 5), (104, 6)])


def test_co_purchase_recommends_product_bought_together():
    model = HybridRecommender(weights=Weights(1, 0, 0, 0)).fit(INTERACTIONS, PRODUCTS, CUSTOMERS)
    top = model.recommend([103], k=1).iloc[0]
    assert top["product_key"] == 2
    assert top["reason_code"] == "BOUGHT_TOGETHER"
    assert top["anchor_product_key"] == 1


def test_never_recommends_already_purchased_products():
    model = HybridRecommender().fit(INTERACTIONS, PRODUCTS, CUSTOMERS)
    recs = model.recommend([101, 102, 103, 104], k=4)
    bought = set(zip(INTERACTIONS.customer_id, INTERACTIONS.product_key))
    assert not any((c, p) in bought for c, p in zip(recs.customer_id, recs.product_key))


def test_cold_start_customer_gets_segment_favourites():
    # 105 has no purchases; SMB customers mostly bought products 1 and 2.
    model = HybridRecommender(weights=Weights(0, 0, 1, 0)).fit(INTERACTIONS, PRODUCTS, CUSTOMERS)
    recs = model.recommend([105], k=2)
    assert set(recs.product_key) == {1, 2}
    assert (recs.reason_code == "POPULAR_IN_SEGMENT").all()


def test_output_shape_and_score_ranges():
    model = HybridRecommender().fit(INTERACTIONS, PRODUCTS, CUSTOMERS)
    recs = model.recommend(CUSTOMERS.customer_id, k=3)
    for _, g in recs.groupby("customer_id"):
        assert g["rank"].tolist() == [1, 2, 3]
        assert g["product_key"].is_unique
        assert g["score"].is_monotonic_decreasing
    for col in ("cooc_score", "content_score", "popularity_score", "margin_score"):
        assert recs[col].between(0, 1).all()


def test_similar_reason_names_shared_attributes():
    model = HybridRecommender(weights=Weights(0, 1, 0, 0)).fit(lines([(101, 1)]), PRODUCTS, CUSTOMERS)
    top = model.recommend([101], k=1).iloc[0]
    # Product 2 shares category, subcategory and price band with product 1.
    assert top["product_key"] == 2
    assert top["reason"] == "Same subcategory a1 as P1"


def test_split_has_no_leakage():
    data = pd.concat([lines([(101, 1)], "2026-01-01"), lines([(101, 1), (101, 3), (102, 4)], "2026-02-01")])
    train, truth = split(data, "2026-02-01", "2026-03-01")
    assert (train["order_date"] < "2026-02-01").all()
    assert truth == {101: {3}, 102: {4}}  # product 1 was already bought by 101


def test_user_metrics():
    m = user_metrics([1, 2, 3], {2, 9}, pd.Series({1: "A", 2: "A", 3: "B", 9: "C"}), k=3)
    assert m["hit"] == 1.0
    assert m["precision"] == pytest.approx(1 / 3)
    assert m["recall"] == pytest.approx(0.5)
    assert m["ndcg"] == pytest.approx((1 / np.log2(3)) / (1 + 1 / np.log2(3)))
    assert m["category_hit"] == 1.0


def test_structure_test_detects_category_loyalty():
    # Every customer buys only from one category.
    loyal = lines([(c, p) for c in range(20) for p in ((1, 2, 3) if c % 2 else (4, 5, 6))])
    result = purchase_structure_test(loyal, PRODUCTS, n_perm=200)
    assert result["category"]["p_value"] < 0.05
