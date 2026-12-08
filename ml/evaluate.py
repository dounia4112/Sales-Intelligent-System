"""Time-based backtesting for the recommender.

For each fold, the model is trained only on orders before the cutoff and
asked for top-k products for every customer who then bought something new
in the test window. "New" means a product the customer had not bought before
the cutoff, because the recommender never suggests products already bought.
"""

from __future__ import annotations

from itertools import product as cartesian
from typing import Callable

import numpy as np
import pandas as pd

from ml.recommender import HybridRecommender, Weights

# (cutoff, end of test window). The first three are used to tune the blend
# weights, the last one is held out to report honest performance.
TUNING_FOLDS = [("2025-10-01", "2026-01-01"), ("2026-01-01", "2026-04-01"), ("2026-04-01", "2026-07-01")]
HOLDOUT_FOLDS = [("2026-07-01", "2026-11-01")]


def split(sales: pd.DataFrame, cutoff: str, end: str):
    """Train rows before cutoff, and each customer's new products in [cutoff, end)."""
    dates = pd.to_datetime(sales["order_date"])
    train = sales[dates < cutoff]
    test = sales[(dates >= cutoff) & (dates < end)]
    seen = set(zip(train["customer_id"], train["product_key"]))
    truth: dict = {}
    for cid, pk in zip(test["customer_id"], test["product_key"]):
        if (cid, pk) not in seen:
            truth.setdefault(cid, set()).add(pk)
    return train, truth


def user_metrics(recs: list, truth: set, category_of: pd.Series, k: int) -> dict:
    """Ranking metrics for one customer."""
    recs = recs[:k]
    hits = [1.0 if p in truth else 0.0 for p in recs]
    dcg = sum(h / np.log2(i + 2) for i, h in enumerate(hits))
    idcg = sum(1 / np.log2(i + 2) for i in range(min(len(truth), k)))
    true_cats = {category_of.get(p) for p in truth}
    return {
        "hit": float(any(hits)),
        "precision": sum(hits) / k,
        "recall": sum(hits) / len(truth),
        "ndcg": dcg / idcg if idcg else 0.0,
        "category_hit": float(any(category_of.get(p) in true_cats for p in recs)),
    }


def backtest(
    make_model: Callable[[], HybridRecommender],
    sales: pd.DataFrame,
    products: pd.DataFrame,
    customers: pd.DataFrame,
    folds,
    k: int = 5,
) -> pd.DataFrame:
    """One row per (fold, customer) with that customer's metrics."""
    category_of = products.set_index("product_key")["category"]
    rows = []
    for cutoff, end in folds:
        train, truth = split(sales, cutoff, end)
        if not truth:
            continue
        model = make_model().fit(train, products, customers)
        recs = model.recommend(sorted(truth), k=k)
        known = set(train["customer_id"])
        for cid, items in truth.items():
            rec_list = recs.loc[recs["customer_id"] == cid].sort_values("rank")["product_key"].tolist()
            rows.append(
                {
                    "fold": cutoff,
                    "customer_id": cid,
                    "returning": cid in known,
                    "recommended": rec_list,
                    **user_metrics(rec_list, items, category_of, k),
                }
            )
    return pd.DataFrame(rows)


def summarise(per_user: pd.DataFrame, n_products: int) -> dict:
    """Average metrics over customers, plus catalogue coverage."""
    out = {"customers": int(len(per_user))}
    for m in ("hit", "precision", "recall", "ndcg", "category_hit"):
        out[m] = round(float(per_user[m].mean()), 4) if len(per_user) else 0.0
    recommended = {p for lst in per_user["recommended"] for p in lst}
    out["coverage"] = round(len(recommended) / n_products, 4) if n_products else 0.0
    return out


class RandomRecommender:
    """Recommends k random products the customer has not bought (chance level)."""

    def __init__(self, seed: int = 0):
        self.rng = np.random.default_rng(seed)

    def fit(self, sales, products, customers):
        self.items_ = products["product_key"].to_numpy()
        self.bought_ = sales.groupby("customer_id")["product_key"].agg(set).to_dict()
        return self

    def recommend(self, customer_ids, k: int = 5) -> pd.DataFrame:
        rows = []
        for cid in customer_ids:
            pool = [p for p in self.items_ if p not in self.bought_.get(cid, set())]
            for rank, p in enumerate(self.rng.choice(pool, size=min(k, len(pool)), replace=False), 1):
                rows.append({"customer_id": cid, "rank": rank, "product_key": int(p)})
        return pd.DataFrame(rows, columns=["customer_id", "rank", "product_key"])


def random_baseline(sales, products, customers, folds, k: int = 5, n_seeds: int = 50) -> dict:
    """Chance-level metrics, averaged over many random seeds."""
    runs = [
        summarise(backtest(lambda s=s: RandomRecommender(s), sales, products, customers, folds, k), len(products))
        for s in range(n_seeds)
    ]
    out = {m: round(float(np.mean([r[m] for r in runs])), 4) for m in runs[0]}
    out["customers"] = runs[0]["customers"]
    return out


def paired_gain(a: pd.DataFrame, b: pd.DataFrame, metric: str = "ndcg", n_boot: int = 2000, seed: int = 0):
    """Mean per-customer gain of model a over model b, with a 90% bootstrap interval."""
    diff = (a.set_index(["fold", "customer_id"])[metric] - b.set_index(["fold", "customer_id"])[metric]).to_numpy()
    rng = np.random.default_rng(seed)
    boots = rng.choice(diff, size=(n_boot, len(diff)), replace=True).mean(axis=1)
    return float(diff.mean()), float(np.quantile(boots, 0.05)), float(np.quantile(boots, 0.95))


def purchase_structure_test(sales, products, n_perm: int = 500, seed: int = 0) -> dict:
    """Is there anything to personalise on?

    For each attribute, compares how often two lines bought by the same
    customer share that attribute, against shuffled data. A high p-value
    means customers' purchases look random with respect to that attribute,
    so no recommender can be expected to beat chance on it.
    """
    lines = sales.merge(products[["product_key", "category", "subcategory", "brand"]], on="product_key")
    groups = lines["customer_id"].to_numpy()

    def same_share(values: np.ndarray) -> float:
        same = total = 0
        for g in np.unique(groups):
            v = values[groups == g]
            if len(v) < 2:
                continue
            _, counts = np.unique(v, return_counts=True)
            same += (counts * (counts - 1) // 2).sum()
            total += len(v) * (len(v) - 1) // 2
        return same / total if total else 0.0

    rng = np.random.default_rng(seed)
    out = {}
    for col in ("category", "subcategory", "brand"):
        values = lines[col].astype(str).to_numpy()
        observed = same_share(values)
        perms = np.array([same_share(rng.permutation(values)) for _ in range(n_perm)])
        out[col] = {
            "observed_same_share": round(observed, 4),
            "chance_same_share": round(float(perms.mean()), 4),
            "p_value": round(float((perms >= observed).mean()), 4),
        }
    return out


def weight_grid(step: float = 0.1, margins=(0.0, 0.05, 0.1)):
    """All weight combinations: margin from `margins`, the rest split on a grid."""
    ticks = np.round(np.arange(0, 1 + 1e-9, step), 4)
    for m in margins:
        for a, b in cartesian(ticks, ticks):
            c = round(1 - m - a - b, 4)
            if c >= -1e-9:
                yield Weights(cooc=float(a), content=float(b), popularity=float(max(c, 0.0)), margin=float(m))


def tune_weights(sales, products, customers, folds=TUNING_FOLDS, k: int = 5):
    """Grid-search the blend weights on the tuning folds.

    Objective: mean NDCG@k, ties broken by hit rate, then by the most even
    split of weight (to avoid extreme settings that fit noise).
    """
    best, best_key, results = None, None, []
    for w in weight_grid():
        per_user = backtest(lambda: HybridRecommender(weights=w), sales, products, customers, folds, k)
        s = summarise(per_user, len(products))
        spread = float(np.std([w.cooc, w.content, w.popularity]))
        key = (round(s["ndcg"], 4), round(s["hit"], 4), -spread)
        results.append({**w.as_dict(), **s})
        if best_key is None or key > best_key:
            best, best_key = w, key
    return best, pd.DataFrame(results)


def choose_weights(sales, products, customers, folds=TUNING_FOLDS, k: int = 5):
    """Tune the weights, but keep them only if they clearly beat the defaults.

    The comparison is made on the same folds the tuning saw, so it is
    already optimistic. If even that gain is not clearly above zero (the
    lower end of its 90% interval is at or below 0), the tuned weights are
    fitting noise and the defaults are kept.
    """
    tuned, grid = tune_weights(sales, products, customers, folds, k)
    default = Weights()
    a = backtest(lambda: HybridRecommender(weights=tuned), sales, products, customers, folds, k)
    b = backtest(lambda: HybridRecommender(weights=default), sales, products, customers, folds, k)
    gain, lo, hi = paired_gain(a, b)
    decision = {
        "tuned_weights": tuned.as_dict(),
        "default_weights": default.as_dict(),
        "ndcg_gain_vs_default": round(gain, 4),
        "gain_90pct_interval": [round(lo, 4), round(hi, 4)],
        "kept": "tuned" if lo > 0 else "default",
    }
    return (tuned if lo > 0 else default), decision, grid
