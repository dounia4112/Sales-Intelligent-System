"""Hybrid product recommender for small, sparse B2B sales data.

The sales history is tiny (about 200 order lines, 47 buying customers, half
of them with a single order), so matrix factorisation would mostly reproduce
popularity. Instead, four simple and explainable signals are blended:

    cooc        products bought by the same customers as the ones this
                customer already bought (item-item cosine on co-purchases)
    content     products similar in category, subcategory, brand and price
                to the ones this customer already bought
    popularity  share of the customer's segment that bought the product,
                shrunk towards global popularity (works for cold start)
    margin      gross-margin rate of the product (a small business boost)

Each signal is scaled to [0, 1] per customer, then combined with weights.
Every recommendation carries a reason built from its strongest signal.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

SIGNALS = ("cooc", "content", "popularity", "margin")

# How much each product attribute counts in the content similarity.
FEATURE_WEIGHTS = {"category": 1.0, "subcategory": 1.0, "brand": 0.5, "price_band": 0.5}


@dataclass(frozen=True)
class Weights:
    cooc: float = 0.4
    content: float = 0.3
    popularity: float = 0.25
    margin: float = 0.05

    def as_dict(self) -> dict[str, float]:
        return asdict(self)


def _scale_rows(m: np.ndarray) -> np.ndarray:
    """Divide each row by its maximum so the best candidate scores 1."""
    top = m.max(axis=1, keepdims=True)
    return np.divide(m, top, out=np.zeros_like(m), where=top > 0)


def _cosine(m: np.ndarray) -> np.ndarray:
    """Cosine similarity between the columns of m, with a zero diagonal."""
    norms = np.sqrt((m * m).sum(axis=0))
    denom = np.outer(norms, norms)
    sim = np.divide(m.T @ m, denom, out=np.zeros((m.shape[1], m.shape[1])), where=denom > 0)
    np.fill_diagonal(sim, 0.0)
    return sim


class HybridRecommender:
    """Blend of co-purchase, content, segment popularity and margin signals.

    Parameters
    ----------
    weights:
        Blend weights for the four signals.
    pop_shrinkage:
        Pseudo-count that pulls segment popularity towards global popularity.
        Segments hold only 13-20 customers, so raw shares are noisy.
    segment_popularity:
        Use the customer's segment for popularity. False gives plain global
        popularity, which is the baseline the hybrid has to beat.
    exclude_purchased:
        Leave out products the customer already bought. Repeat purchases of
        the same product are rare in this data (3 customer-product pairs).
    """

    def __init__(
        self,
        weights: Weights | None = None,
        pop_shrinkage: float = 5.0,
        segment_popularity: bool = True,
        exclude_purchased: bool = True,
    ):
        self.weights = weights or Weights()
        self.pop_shrinkage = pop_shrinkage
        self.segment_popularity = segment_popularity
        self.exclude_purchased = exclude_purchased

    # ------------------------------------------------------------------ fit

    def fit(self, interactions: pd.DataFrame, products: pd.DataFrame, customers: pd.DataFrame):
        """Learn the signals.

        interactions: customer_id, product_key, unit_price, cost, quantity
                      (one row per order line; only past data, no leakage)
        products:     product_key, product_name, category, subcategory, brand, unit_price
        customers:    customer_id, segment
        """
        self.products_ = products.set_index("product_key").sort_index()
        self.items_ = self.products_.index.to_numpy()
        item_pos = pd.Series(np.arange(len(self.items_)), index=self.items_)

        inter = interactions[interactions["product_key"].isin(item_pos.index)]
        self.users_ = np.sort(inter["customer_id"].unique())
        user_pos = pd.Series(np.arange(len(self.users_)), index=self.users_)

        # Binary customer x product purchase matrix.
        r = np.zeros((len(self.users_), len(self.items_)))
        r[user_pos[inter["customer_id"]].to_numpy(), item_pos[inter["product_key"]].to_numpy()] = 1.0
        self.purchases_ = r
        self.user_pos_ = user_pos

        self.cooc_sim_ = _cosine(r)
        self.content_sim_ = _cosine(self._product_features().T)

        # Popularity = share of buying customers who bought the product.
        n_users = max(len(self.users_), 1)
        self.global_pop_ = r.sum(axis=0) / n_users
        self.segment_of_ = customers.set_index("customer_id")["segment"]
        self.segment_pop_ = {}
        user_segments = self.segment_of_.reindex(self.users_).to_numpy()
        for seg in self.segment_of_.dropna().unique():
            rows = r[user_segments == seg]
            k = self.pop_shrinkage
            self.segment_pop_[seg] = (rows.sum(axis=0) + k * self.global_pop_) / (len(rows) + k)

        self.margin_ = self._margin_scores(inter)
        return self

    def _product_features(self) -> np.ndarray:
        """One-hot product attributes, weighted, one row per product."""
        p = self.products_.copy()
        # Price band from catalogue price terciles.
        if len(p) >= 3:
            p["price_band"] = pd.qcut(p["unit_price"].rank(method="first"), 3, labels=["low", "mid", "high"])
        else:
            p["price_band"] = "mid"
        blocks = []
        for col, w in FEATURE_WEIGHTS.items():
            dummies = pd.get_dummies(p[col].astype(str), prefix=col).to_numpy(dtype=float)
            blocks.append(dummies * np.sqrt(w))
        return np.hstack(blocks)

    def _margin_scores(self, inter: pd.DataFrame) -> np.ndarray:
        """Quantity-weighted gross-margin rate per product, scaled to [0, 1].

        Products never sold get their category average, then the overall average.
        """
        lines = inter.assign(rev=inter["unit_price"] * inter["quantity"], cst=inter["cost"] * inter["quantity"])
        by_product = lines.groupby("product_key")[["rev", "cst"]].sum()
        rate = (1 - by_product["cst"] / by_product["rev"]).reindex(self.items_)
        category = self.products_["category"]
        rate = rate.fillna(rate.groupby(category).transform("mean")).fillna(rate.mean()).fillna(0.0)
        lo, hi = rate.min(), rate.max()
        return ((rate - lo) / (hi - lo)).to_numpy() if hi > lo else np.zeros(len(rate))

    # ------------------------------------------------------------ recommend

    def score(self, customer_ids) -> dict[str, np.ndarray]:
        """Per-signal scores in [0, 1], each of shape (customers, products)."""
        customer_ids = list(customer_ids)
        bought = np.zeros((len(customer_ids), len(self.items_)))
        for row, cid in enumerate(customer_ids):
            if cid in self.user_pos_.index:
                bought[row] = self.purchases_[self.user_pos_[cid]]
        n_bought = bought.sum(axis=1, keepdims=True)

        cooc = bought @ self.cooc_sim_
        content = np.divide(bought @ self.content_sim_, n_bought, out=np.zeros_like(bought), where=n_bought > 0)

        pop = np.tile(self.global_pop_, (len(customer_ids), 1))
        if self.segment_popularity:
            for row, cid in enumerate(customer_ids):
                seg = self.segment_of_.get(cid)
                if seg in self.segment_pop_:
                    pop[row] = self.segment_pop_[seg]

        margin = np.tile(self.margin_, (len(customer_ids), 1))
        signals = {
            "cooc": _scale_rows(cooc),
            "content": _scale_rows(content),
            "popularity": _scale_rows(pop),
            "margin": margin,
        }
        signals["_bought"] = bought
        return signals

    def recommend(self, customer_ids, k: int = 5) -> pd.DataFrame:
        """Top-k products per customer, with signal scores and a reason."""
        customer_ids = list(customer_ids)
        sig = self.score(customer_ids)
        bought = sig.pop("_bought")
        w = self.weights.as_dict()
        total = sum(w[s] * sig[s] for s in SIGNALS)
        if self.exclude_purchased:
            total = np.where(bought > 0, -np.inf, total)

        rows = []
        for row, cid in enumerate(customer_ids):
            # Ties broken by global popularity, then product key, so output is stable.
            order = np.lexsort((self.items_, -self.global_pop_, -total[row]))
            top = [i for i in order if np.isfinite(total[row, i])][:k]
            bought_idx = np.flatnonzero(bought[row])
            for rank, i in enumerate(top, start=1):
                contrib = {s: w[s] * sig[s][row, i] for s in SIGNALS}
                rec = {
                    "customer_id": cid,
                    "rank": rank,
                    "product_key": int(self.items_[i]),
                    "score": float(total[row, i]),
                    **{f"{s}_score": float(sig[s][row, i]) for s in SIGNALS},
                }
                rec.update(self._reason(cid, i, contrib, bought_idx))
                rows.append(rec)
        return pd.DataFrame(rows)

    def _reason(self, cid, item: int, contrib: dict, bought_idx: np.ndarray) -> dict:
        """Explain a recommendation by its largest weighted signal."""
        p = self.products_.iloc[item]
        main = max(contrib, key=contrib.get)
        anchor = None
        if main in ("cooc", "content") and len(bought_idx):
            sim = self.cooc_sim_ if main == "cooc" else self.content_sim_
            anchor = bought_idx[np.argmax(sim[item, bought_idx])]
        if anchor is not None:
            a = self.products_.iloc[anchor]
            if main == "cooc":
                code, text = "BOUGHT_TOGETHER", f"Customers who bought {a['product_name']} also bought this"
            else:
                shared = [f"{col} {p[col]}" for col in ("subcategory", "brand") if p[col] == a[col]]
                if not shared and p["category"] == a["category"]:
                    shared = [f"category {p['category']}"]
                code = "SIMILAR"
                text = (f"Same {' and '.join(shared)} as {a['product_name']}" if shared
                        else f"Similar price point to {a['product_name']}")
        elif main == "margin":
            code, text = "HIGH_MARGIN", f"High-margin {p['category']} product"
        else:
            seg = self.segment_of_.get(cid) if self.segment_popularity else None
            code = "POPULAR_IN_SEGMENT" if isinstance(seg, str) else "POPULAR"
            text = f"Popular with {seg} accounts" if isinstance(seg, str) else "Popular across all accounts"
        return {
            "reason_code": code,
            "reason": text,
            "anchor_product_key": int(self.items_[anchor]) if anchor is not None else None,
        }
