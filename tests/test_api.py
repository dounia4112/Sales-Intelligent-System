"""API tests: every route answers, the figures add up, bad input is refused."""

import pytest
from fastapi.testclient import TestClient

from backend.data import get_store
from backend.main import app

client = TestClient(app)


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_meta_lists_periods_and_filters():
    meta = client.get("/api/meta").json()
    assert meta["periods"][0] == "all"
    assert meta["segments"] and meta["categories"]


@pytest.mark.parametrize("path", ["/api/overview", "/api/accounts", "/api/products", "/api/operations"])
def test_every_period_works(path):
    for period in get_store().periods:
        r = client.get(path, params={"period": period})
        assert r.status_code == 200, (path, period, r.text)


@pytest.mark.parametrize("path", ["/api/overview", "/api/accounts", "/api/products", "/api/operations"])
def test_unknown_period_is_refused(path):
    r = client.get(path, params={"period": "1999"})
    assert r.status_code == 400
    assert "period must be one of" in r.json()["detail"]


def test_period_figures_add_up_to_all_time():
    store = get_store()
    total = client.get("/api/overview").json()["figures"]["revenue"]
    by_year = sum(client.get("/api/overview", params={"period": p}).json()["figures"]["revenue"]
                  for p in store.periods if p != "all")
    assert by_year == pytest.approx(total, abs=0.05)


def test_overview_matches_accounts_and_products():
    ov = client.get("/api/overview").json()["figures"]
    accounts = client.get("/api/accounts").json()
    products = client.get("/api/products").json()
    assert sum(a["revenue"] for a in accounts) == pytest.approx(ov["revenue"], abs=0.5)
    unassigned = next((c["revenue"] for c in client.get("/api/overview").json()["categories"]
                       if c["name"] == "Unassigned"), 0)
    assert sum(p["revenue"] for p in products) + unassigned == pytest.approx(ov["revenue"], abs=0.5)
    assert len(accounts) == ov["accounts_total"]


def test_account_detail_has_five_picks_not_already_bought():
    account_id = client.get("/api/accounts").json()[0]["id"]
    a = client.get(f"/api/accounts/{account_id}").json()
    assert len(a["picks"]) == 5
    assert [p["rank"] for p in a["picks"]] == [1, 2, 3, 4, 5]
    bought = {h["product"] for h in a["history"]}
    assert not bought & {p["product"] for p in a["picks"]}


def test_unknown_account_is_404():
    assert client.get("/api/accounts/1").status_code == 404


def test_operations_counts_each_order_once():
    ops = client.get("/api/operations").json()
    assert ops["orders"] == get_store().orders["order_id"].nunique()
    assert ops["paid"] + ops["awaiting_payment"] <= ops["orders"]


def test_model_reports_baselines():
    m = client.get("/api/model").json()
    assert m["model"] and m["random"] and m["popular"]
    assert 0 <= m["model"]["hit"] <= 1


def test_unknown_api_route_is_json_404():
    r = client.get("/api/nothing-here")
    assert r.status_code == 404 and "detail" in r.json()
