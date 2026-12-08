"""Loads the marts once and answers every question the API asks.

The data is small (a few hundred rows), so it lives in memory as pandas
DataFrames and every request is computed on the fly.
"""

import json
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("DATA_DIR", HERE / "data"))

REASON_LABELS = {
    "BOUGHT_TOGETHER": "Bought together",
    "SIMILAR": "Similar product",
    "POPULAR_IN_SEGMENT": "Popular in segment",
    "POPULAR": "Popular overall",
    "HIGH_MARGIN": "Good margin",
}


def records(df: pd.DataFrame) -> list[dict]:
    """DataFrame rows as plain dicts, with NaN turned into None for JSON."""
    return df.astype(object).where(df.notna(), None).to_dict("records")


def days_between(a: pd.Series, b: pd.Series) -> pd.Series:
    return (pd.to_datetime(b) - pd.to_datetime(a)).dt.days


def terms_days(terms: str) -> int:
    """'Net 30' allows 30 days after the invoice; 'Prepaid' allows none."""
    m = re.search(r"\d+", terms or "")
    return int(m.group()) if m else 0


@dataclass
class Store:
    customers: pd.DataFrame
    products: pd.DataFrame
    lines: pd.DataFrame
    targets: pd.DataFrame
    orders: pd.DataFrame
    campaigns: pd.DataFrame
    inventory: pd.DataFrame
    recs: pd.DataFrame
    backtest: pd.DataFrame
    report: dict

    # ---------- filters ----------
    @property
    def periods(self) -> list[str]:
        years = sorted(self.lines["year"].unique(), reverse=True)
        return ["all", *years]

    def check_period(self, period: str) -> str:
        if period not in self.periods:
            raise ValueError(f"period must be one of {', '.join(self.periods)}")
        return period

    def lines_in(self, period: str) -> pd.DataFrame:
        return self.lines if period == "all" else self.lines[self.lines["year"] == period]

    # ---------- views ----------
    def meta(self) -> dict:
        return {
            "periods": self.periods,
            "segments": sorted(self.customers["segment"].unique()),
            "categories": sorted(self.products["category"].unique()),
            "model": str(self.recs["model_version"].iloc[0]) if len(self.recs) else None,
            "generated": str(self.recs["generated_at"].max())[:10] if len(self.recs) else None,
            "stock_date": str(self.inventory["date"].max())[:10] if len(self.inventory) else None,
            "accounts": len(self.customers),
        }

    def overview(self, period: str) -> dict:
        ls = self.lines_in(period)
        rev, cost = float(ls["net"].sum()), float(ls["cost_total"].sum())
        orders = int(ls["order_id"].nunique())
        targets = self.targets if period == "all" else self.targets[self.targets["month"].str.startswith(period)]
        monthly = ls.groupby("month")["net"].sum()
        months = [{"month": m, "revenue": round(float(monthly.get(m, 0.0)), 2), "plan": int(p)}
                  for m, p in zip(targets["month"], targets["target_revenue"])]

        cats = ls.groupby("category")["net"].sum().sort_values(ascending=False)
        top = (ls.groupby("customer_id").agg(revenue=("net", "sum"), orders=("order_id", "nunique"))
               .sort_values("revenue", ascending=False).head(6)
               .join(self.customers.set_index("customer_id")[["customer_name", "segment", "region"]]))
        return {
            "figures": {
                "revenue": round(rev, 2), "gross_profit": round(rev - cost, 2),
                "gross_margin": (rev - cost) / rev if rev else None,
                "orders": orders, "lines": len(ls), "average_order": rev / orders if orders else None,
                "accounts_buying": int(ls["customer_id"].nunique()), "accounts_total": len(self.customers),
                "plan": int(targets["target_revenue"].sum()),
                "months_on_plan": sum(1 for m in months if m["revenue"] >= m["plan"]),
            },
            "months": months,
            "categories": [{"name": c, "revenue": round(float(v), 2), "share": float(v) / rev if rev else 0}
                           for c, v in cats.items()],
            "top_accounts": [{"id": int(cid), "name": r.customer_name, "segment": r.segment, "region": r.region,
                              "orders": int(r.orders), "revenue": round(float(r.revenue), 2)}
                             for cid, r in top.iterrows()],
        }

    def accounts(self, period: str) -> list[dict]:
        ls = self.lines_in(period)
        agg = ls.groupby("customer_id").agg(orders=("order_id", "nunique"), revenue=("net", "sum"),
                                            last_order=("order_date", "max"))
        df = self.customers.set_index("customer_id").join(agg)
        df["orders"] = df["orders"].fillna(0).astype(int)
        df["revenue"] = df["revenue"].fillna(0).round(2)
        df["credit_used"] = (df["revenue"] / df["credit_limit"]).where(df["credit_limit"] > 0)
        df = df.reset_index().rename(columns={"customer_id": "id", "customer_name": "name"})
        return records(df[["id", "name", "segment", "region", "account_manager", "orders", "revenue",
                           "last_order", "credit_used"]])

    def account(self, customer_id: int) -> dict | None:
        row = self.customers[self.customers["customer_id"] == customer_id]
        if row.empty:
            return None
        c = row.iloc[0]
        hist = self.lines[self.lines["customer_id"] == customer_id].sort_values("order_date", ascending=False)
        hist = hist.merge(self.products[["product_key", "product_name"]], on="product_key", how="left")
        picks = (self.recs[self.recs["customer_id"] == customer_id].sort_values("rank")
                 .merge(self.products, on="product_key", how="left"))
        inv = self.orders[self.orders["customer_id"] == customer_id]
        return {
            "id": int(c.customer_id), "name": c.customer_name, "segment": c.segment, "region": c.region,
            "city": c.city, "contact": c.primary_contact, "account_manager": c.account_manager,
            "payment_terms": c.payment_terms, "credit_limit": int(c.credit_limit),
            "orders": int(hist["order_id"].nunique()), "spent": round(float(hist["net"].sum()), 2),
            "products_bought": int(hist["product_key"].nunique()),
            "last_order": hist["order_date"].iloc[0] if len(hist) else None,
            "invoices": {"total": len(inv), "open": int(inv["payment_date"].isna().sum())},
            "history": [{"date": r.order_date, "order_id": r.order_id, "product": r.product_name or "Unknown product",
                         "category": r.category, "quantity": int(r.quantity), "net": round(float(r.net), 2)}
                        for r in hist.itertuples()],
            "picks": [{"rank": int(r.rank), "product": r.product_name, "category": r.category,
                       "subcategory": r.subcategory, "brand": r.brand, "price": float(r.unit_price),
                       "score": round(float(r.score), 4), "reason": r.reason,
                       "reason_label": REASON_LABELS.get(r.reason_code, "Recommended")}
                      for r in picks.itertuples()],
        }

    def products_view(self, period: str) -> list[dict]:
        ls = self.lines_in(period)
        agg = ls.groupby("product_key").agg(units=("quantity", "sum"), revenue=("net", "sum"),
                                            cost=("cost_total", "sum"))
        df = self.products.set_index("product_key").join(agg)
        df["units"] = df["units"].fillna(0).astype(int)
        df["revenue"] = df["revenue"].fillna(0).round(2)
        df["margin"] = ((df["revenue"] - df["cost"]) / df["revenue"]).where(df["revenue"] > 0)
        latest = self.inventory[self.inventory["date"] == self.inventory["date"].max()]
        df = df.join(latest.set_index("product_key")["units"].rename("stock"))
        df = df.reset_index().rename(columns={"product_key": "id", "product_name": "name", "unit_price": "price"})
        df["id"] = df["id"].astype(int)
        df["stock"] = df["stock"].astype("Int64")
        return records(df[["id", "name", "category", "subcategory", "brand", "price", "units", "revenue",
                           "margin", "stock"]])

    def operations(self, period: str) -> dict:
        os_ = self.orders if period == "all" else self.orders[self.orders["order_date"].str.startswith(period)]
        stages = [
            ("Order to ship", "order_date", "ship_date"),
            ("Ship to delivery", "ship_date", "delivery_date"),
            ("Delivery to invoice", "delivery_date", "invoice_date"),
            ("Invoice to payment", "invoice_date", "payment_date"),
        ]
        stage_days = []
        for label, a, b in stages:
            d = days_between(os_[a], os_[b]).dropna()
            stage_days.append({"label": label, "days": round(float(d.mean()), 1) if len(d) else None})

        paid = os_[os_["payment_date"].notna() & os_["invoice_date"].notna()].copy()
        paid["allowed"] = paid["customer_id"].map(self.customers.set_index("customer_id")["payment_terms"]).map(terms_days)
        paid["to_cash"] = days_between(paid["order_date"], paid["payment_date"])
        paid["late_by"] = days_between(paid["invoice_date"], paid["payment_date"]) - paid["allowed"]
        slow = paid.sort_values("to_cash", ascending=False).head(5).merge(
            self.customers[["customer_id", "customer_name"]], on="customer_id", how="left")
        ship = days_between(os_["order_date"], os_["ship_date"]).dropna()

        camps = self.campaigns if period == "all" else self.campaigns[self.campaigns["start_date"].str.startswith(period)]
        inv = self.inventory.assign(month=self.inventory["date"].str[:7]).groupby("month")["units"].sum()
        return {
            "orders": len(os_),
            "stages": stage_days,
            "paid": len(paid),
            "paid_late": int((paid["late_by"] > 0).sum()),
            "awaiting_payment": int(os_["payment_date"].isna().sum()),
            "slowest_ship_days": int(ship.max()) if len(ship) else None,
            "slowest_to_cash": [{"order_id": r.order_id, "account": r.customer_name, "customer_id": int(r.customer_id),
                                 "order_date": r.order_date, "days": int(r.to_cash), "late_by": int(r.late_by)}
                                for r in slow.itertuples()],
            "campaigns": records(camps.drop(columns=["campaign_key"])),
            "stock": [{"month": m, "units": int(u)} for m, u in inv.items()],
        }

    def model(self) -> dict:
        hold = self.backtest[(self.backtest["split"] == "holdout") & (self.backtest["segment"] == "all")]
        scores = {r.model: {"customers": int(r.customers), "hit": float(r.hit), "ndcg": float(r.ndcg)}
                  for r in hold.itertuples()}
        in_use = "hybrid_tuned" if self.report.get("weight_selection", {}).get("kept") == "tuned" else "hybrid_default"
        pattern = {k: v["p_value"] for k, v in self.report.get("purchase_structure_test", {}).items()}
        folds = self.report.get("holdout_folds") or [[None, None]]
        return {
            "in_use": in_use,
            "model": scores.get(in_use),
            "random": scores.get("random (chance level)"),
            "popular": scores.get("global_popularity (baseline)"),
            "holdout": {"start": folds[0][0], "end": folds[0][1]},
            "pattern_p_values": pattern,
            "pattern_found": any(p < 0.05 for p in pattern.values()) if pattern else None,
        }


def _read(name: str, **kw) -> pd.DataFrame:
    return pd.read_parquet(DATA_DIR / f"{name}.parquet", **kw)


def _date(s: pd.Series) -> pd.Series:
    return s.astype(str).str[:10].where(s.notna(), None)


@lru_cache(maxsize=1)
def get_store() -> Store:
    customers = _read("dim_customer")
    products = _read("dim_product")
    sales = _read("fact_sales")

    lines = sales.copy()
    lines["order_date"] = _date(lines["order_date"])
    lines["year"] = lines["order_date"].str[:4]
    lines["month"] = lines["order_date"].str[:7]
    lines["net"] = lines["line_total"] * (1 - lines["discount"])          # revenue after discount
    lines["cost_total"] = lines["cost"] * lines["quantity"]             # cost is per unit
    lines = lines.merge(products[["product_key", "category"]], on="product_key", how="left")
    lines["category"] = lines["category"].fillna("Unassigned")

    targets = _read("fact_sales_targets")
    targets["month"] = _date(targets["date"]).str[:7]
    targets = targets.sort_values("month")[["month", "target_revenue"]]

    # The source repeats some orders with different dates: keep the first row of each.
    orders = _read("fact_order_process").drop_duplicates("order_id")
    for col in ["order_date", "ship_date", "delivery_date", "invoice_date", "payment_date"]:
        orders[col] = _date(orders[col])

    camps = _read("dim_campaign")
    spend = _read("fact_campaign_spend").groupby("campaign_key").agg(
        impressions=("impressions", "sum"), clicks=("clicks", "sum"), spent=("spend", "sum"))
    promo = _read("fact_promotion_coverage").groupby("campaign_key").size().rename("products")
    camps = camps.set_index("campaign_key").join(spend).join(promo).reset_index()
    camps[["impressions", "clicks", "products"]] = camps[["impressions", "clicks", "products"]].fillna(0).astype(int)
    camps["spent"] = camps["spent"].fillna(0).round(2)
    camps["start_date"], camps["end_date"] = _date(camps["start_date"]), _date(camps["end_date"])
    camps = camps.sort_values("start_date")

    inventory = _read("fact_inventory")
    inventory["date"] = _date(inventory["date"])

    report_path = DATA_DIR / "recommender_metrics.json"
    report = json.loads(report_path.read_text()) if report_path.exists() else {}

    return Store(customers=customers, products=products, lines=lines, targets=targets, orders=orders,
                 campaigns=camps, inventory=inventory, recs=_read("fact_recommendations"),
                 backtest=_read("fact_rec_backtest"), report=report)
