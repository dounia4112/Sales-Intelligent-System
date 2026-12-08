# Sales Intelligence System

**[▶ Open the live dashboard](https://dounia4112.github.io/Sales-Intelligent-System/dashboard/html/)**

An end-to-end sales analytics project. Messy operational data comes in as a
23-sheet Excel export. It is cleaned and modelled into a star schema in DuckDB,
exported as Parquet, and turned into a three-page dashboard.

The dashboard answers three questions:

| Page | Question |
|---|---|
| **Revenue Pulse** | Are we hitting the sales plan, and is the margin holding? |
| **Customers & Markets** | Where does revenue come from, and how concentrated is it? |
| **Order to Cash & Campaigns** | How long does a sale take to become cash, and which campaigns cost too much? |

## How it works

```
data/raw/dataset.xlsx            23 sheets: orders, line items, customers, products,
        │                        shipments, invoices, payments, campaigns, targets…
        ▼  etl/extract.py
  DuckDB  raw.*                  every sheet loaded as-is (an untouched landing copy)
        │
        ▼  etl/clean.py
  DuckDB  staging.stg_*          typed, joined, de-duplicated, test rows removed
        │
        ▼  etl/load.py
  DuckDB  marts.dim_* / fact_*   star schema for reporting
        │
        ├─▶ ml/recommend.py
        │   DuckDB  marts.fact_recommendations / fact_rec_backtest
        │                        top-5 products per customer, with reasons
        ▼  etl/export_to_parquets.py
data/processed/*.parquet         one file per mart table
        │
        ▼
dashboard/html/index.html        interactive dashboard (also the Power BI source tables)
```

All of the database work happens in one local file, `warehouse/warehouse.duckdb`.
No server is needed.

### 1. Extract: `etl/extract.py`
Reads every sheet of `data/raw/dataset.xlsx` and copies it unchanged into the
`raw` schema. Nothing is fixed at this stage, so any number can be traced back
to the source.

### 2. Clean: `etl/clean.py`
Builds the `staging` schema:
- **Customers:** merges the customer master, addresses, cities, primary contacts and credit limits, and drops `TEST` accounts.
- **Products:** splits `Category|Subcategory` strings, normalises their casing, gives each product a surrogate key and drops test products.
- **Orders:** combines the 2025 and 2026 order sheets into one table.
- **Sales lines:** joins line items to orders, customers, products and ship-to / bill-to cities.
- **Inventory:** unpivots the wide month-per-column sheet into one row per product per month.
- **Campaigns:** removes duplicate rows from the campaign log and splits it into a campaign list and daily spend.
- **Order process:** stitches together order, ship, delivery, invoice and payment dates for each order.
- **Targets:** converts monthly revenue targets into dates.

### 3. Load: `etl/load.py`
Publishes the `marts` star schema:

| Dimensions | Facts |
|---|---|
| `dim_customer`: segment, region, account manager, payment terms, credit limit | `fact_sales`: one row per order line (quantity, price, cost, discount, total) |
| `dim_product`: category, subcategory, brand, supplier | `fact_sales_targets`: monthly revenue target |
| `dim_date`: daily calendar over the order range | `fact_order_process`: order → ship → deliver → invoice → pay dates |
| `dim_geo`: city and region | `fact_campaign_spend`: daily impressions, clicks and spend per campaign |
| `dim_campaign`: channel, dates, budget | `fact_inventory`: monthly units on hand per product |
| | `fact_promotion_coverage`: which products each campaign promoted |

### 4. Export: `etl/export_to_parquets.py`
Writes each `marts` table to `data/processed/<table>.parquet`. Power BI and the
HTML dashboard both read from these files.

### 5. Recommend: `ml/recommend.py`
Suggests the next 5 products to offer each customer, and says why.

The history is small: 197 order lines, 47 buying customers, half of whom
ordered only once. Matrix factorisation would mostly echo popularity, so the
model ([`ml/recommender.py`](ml/recommender.py)) blends four simple signals:

| Signal | Meaning | Default weight |
|---|---|---|
| Co-purchase | bought by the same customers as products this customer already has | 0.40 |
| Content | same category, subcategory, brand or price band as past purchases | 0.30 |
| Segment popularity | share of the customer's segment that bought it, shrunk towards overall popularity | 0.25 |
| Margin | gross-margin rate of the product | 0.05 |

- Products a customer already bought are left out, because repeat purchases of the same product are rare (3 pairs).
- Customers with no orders get segment favourites.
- Each row has a `reason_code` and a readable `reason`, such as *"Customers who bought Audio M020 also bought this"*.

**Evaluation** ([`ml/evaluate.py`](ml/evaluate.py)). Every model is trained only on orders before a cutoff, then scored on what customers bought next:
- Weights are tuned on three windows (Oct 2025 – Jun 2026), and results are reported on Jul – Oct 2026, a window the tuning never saw.
- Each model is compared with random picks and with global popularity.
- Tuned weights are used only if they beat the defaults with a 90% bootstrap interval above zero. Otherwise the defaults are kept.

**Result: on this dataset no model beats chance.** On the held-out window, the
hybrid's NDCG@5 is 0.067, the same as random picks (0.066). Tuning reached 0.114
on the windows it was fitted to, but fell to 0.026 on the new one, so the
defaults are kept. A built-in purchase-pattern check explains why: customers
buy from the same category (p = 0.26), subcategory (p = 0.29) or brand
(p = 0.31) no more often than chance, and segments don't favour particular
categories. The purchases carry no pattern to learn.
The pipeline prints this check on every run. On data where it does find a
pattern, the same backtest will show whether the model beats the baselines.
Full scores are in [`reports/recommender_metrics.json`](reports/recommender_metrics.json)
and `marts.fact_rec_backtest`.

## The web app

A deployable web app for the sales team: a **FastAPI** backend that serves the
marts as a JSON API, and a **React** frontend (Vite) that calls it. Both run in
one Docker container, so it deploys to Render as a single web service.

It has five views, switched from the top bar:

- **Overview:** net revenue (after discounts), gross margin, orders, average
  order and accounts buying, then monthly revenue against plan, the category
  mix and the top accounts.
- **Accounts:** every account with orders, net revenue, last order and credit
  used. Search, filter by segment, sort any column, click a row to open it.
- **Products:** the catalogue with units sold, net revenue, margin and stock.
- **Operations:** the order-to-cash journey, the slowest orders to pay, stock
  over time and campaign results.
- **Recommend:** each account as an index card with its five next best
  products, the reason for each, its order history and how far to trust the picks.

The period switch (All time / 2026 / 2025), filters, sorting and the selected
account all live in the URL, so any view can be shared as a link.

```
backend/
  main.py          FastAPI app: /api/* routes, and serves the built frontend
  data.py          loads the marts once and computes every view
  export_data.py   copies the columns the app needs into backend/data
  data/            the app's own copy of the marts (committed, see below)
frontend/
  src/pages/       Overview, Accounts, Products, Operations, Recommend
  src/components/  charts, tables, loading / error / empty states
Dockerfile         builds the frontend, then runs the API with uvicorn
render.yaml        Render Blueprint for one Docker web service
```

### API

| Route | Returns |
|---|---|
| `GET /api/health` | `{"status": "ok"}`, used by Render's health check |
| `GET /api/meta` | periods, segments, categories, model version |
| `GET /api/overview?period=all` | headline figures, monthly revenue vs plan, category mix, top accounts |
| `GET /api/accounts?period=all` | one row per account |
| `GET /api/accounts/{id}` | the account card: details, order history, five picks, open invoices |
| `GET /api/products?period=all` | one row per product, with stock |
| `GET /api/operations?period=all` | order-to-cash stages, late payments, campaigns, stock by month |
| `GET /api/model` | the backtest result against random and most-popular picks |

`period` is `all` or a year present in the data; anything else returns 400.
Interactive docs are at `/docs` once the app is running.

### Run it locally

```bash
pip install -r requirements.txt
uvicorn backend.main:app --reload          # API on http://localhost:8000

cd frontend
npm install
npm run dev                                # app on http://localhost:5173, /api goes to :8000
```

Or run exactly what Render runs:

```bash
docker build -t sales-intelligence .
docker run -p 10000:10000 sales-intelligence   # http://localhost:10000
```

### Deploy to Render

1. Refresh the app's data and commit it. Render builds from the Git
   repository, and `data/` is git-ignored, so the app keeps its own slim copy
   in `backend/data` (only the columns it reads, no customer emails, phone
   numbers or street addresses):

   ```bash
   python -m backend.export_data
   git add backend/data
   ```

2. Push the repository to GitHub.
3. In the Render dashboard choose **New > Blueprint**, pick the repository,
   and apply. `render.yaml` creates one free Docker web service with
   `/api/health` as its health check. Render sets `PORT`; the container
   listens on it.

Every push to the branch redeploys. To update the numbers, rerun the pipeline,
then `python -m backend.export_data` and commit `backend/data`.

`fact_order_process` holds 97 rows for 80 orders (some orders appear twice
with different dates); the API keeps the first row of each order.

## The dashboard

[`dashboard/html/index.html`](dashboard/html/index.html) is a single
self-contained file. It needs no install and no server. Download it and open it
in any browser. The data is embedded in the file, and every number is
calculated in the browser.

- **Filters:** Period (All / 2025 / 2026), Region and Segment update every card on every page.
- **Detail:** hover over a chart, bar or stage to see the exact figures. The account table can be sorted by any column.
- **Layout:** works in light and dark mode, and on phones.

A fourth page, **Recommend** ([`dashboard/html/recommendations.html`](dashboard/html/recommendations.html)),
is the sales rep's view of the recommender. Pick an account from the list
(search by name or filter by segment) to see:

- **The account:** segment, region, account manager, terms, orders and net spend.
- **Offer next:** the five products it has not bought yet, each with its reason and
  a bar that splits the score into the four clues (bought together, similar product,
  popular in segment, margin).
- **Bought so far:** the orders the picks are based on.
- **How far to trust these picks:** the backtest result in plain words, against
  random picks and the most popular products.

Unlike the other three pages, this one is generated: `python dashboard/build_recommendations.py`
fills [`dashboard/recommendations.template.html`](dashboard/recommendations.template.html)
with the latest Parquet data. The selected account is kept in the URL
(`recommendations.html#account=1003`), so a link opens on that account.

Each page leads with a summary, then gives the detail. One colour convention
runs through every chart:

- **Blue** is the actual value.
- **Grey track** is the plan or target.
- **Red** marks something that needs attention.
- **Teal** and **purple** tell categories apart, such as the leading region or a customer segment.

### What the data shows

- **Targets:** revenue was $526.6K at a 36.9% gross margin, 95.4% of target. It missed target in 19 of 20 months, always by 2–7%. A miss that consistent suggests the targets are set slightly too high.
- **Concentration:** 25 of the 47 active accounts produce 80% of revenue. The top 10 produce 45%.
- **Cash cycle:** it takes 32.6 days on average to go from order to cash, and 67% of that is waiting for payment after the invoice.
- **Payment terms:** prepaid customers pay about 25 days after the invoice, while Net 60 customers pay about 40 days early. The recorded terms don't match real behaviour.
- **Campaigns:** Black Friday clicks cost $1.84, about 7× the median campaign.

### Known data issues

- `line_total` does not subtract `discount`, so revenue may be overstated on discounted lines.
- `dim_date` starts at the first order date (2025-02-07). Targets (from 2025-02-01) and inventory (from 2025-01) start earlier, so a full calendar is needed before relating them in Power BI.
- Order channel codes 10 / 20 / 30 / 40 have no names in the source.
- Three sales lines have no matching product, and appear as *Unassigned*.

## Running the pipeline

The raw Excel file and the DuckDB warehouse are git-ignored. To run the
pipeline, put the source file at `data/raw/dataset.xlsx` first.

```bash
pip install -r requirements.txt
python etl/extract.py
python etl/clean.py
python etl/load.py
python -m ml.recommend
python etl/export_to_parquets.py
python dashboard/build_recommendations.py
python -m backend.export_data
python -m pytest
```

## Repository layout

```
etl/                   extract → clean → load → export scripts
ml/                    recommender, backtesting and the run script
tests/                 unit tests for the recommender
reports/               model evaluation results
backend/               FastAPI app: the JSON API and the app's data copy
frontend/              React app (Vite)
dashboard/html/        the interactive HTML dashboard
data/                  raw and processed data (git-ignored)
warehouse/             DuckDB database file (git-ignored)
requirements.txt
```

## Tech stack

Python · pandas · NumPy · DuckDB · Parquet · FastAPI · React · Vite · Docker · Render · Power BI · HTML / CSS / JavaScript
(hand-drawn SVG charts, no charting library)
