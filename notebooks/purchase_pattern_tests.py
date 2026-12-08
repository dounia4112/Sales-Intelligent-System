# %% [markdown]
# # Is there a buying pattern to learn?
#
# Before trusting any recommender, check that the sales data has structure a
# model could learn. This notebook runs three tests on the Sales Intelligence
# System marts:
#
# 1. **Shuffle (permutation) test**: do customers stick to the same category,
#    subcategory or brand more often than chance?
# 2. **Chi-square test**: do segments or regions prefer particular categories?
# 3. **Dispersion test**: are some products clearly more popular than others?
#
# A p-value below 0.05 means "a real pattern"; above it means the data looks
# like chance on that question.
#
# **Inputs** (from `etl/export_to_parquets.py`): `fact_sales.parquet`,
# `dim_product.parquet`, `dim_customer.parquet`. On Kaggle, upload the
# `data/processed` folder as a dataset; the files are found automatically under
# `/kaggle/input`. Locally, the script reads `data/processed`.
#
# Kaggle script or notebook: each `# %%` block is one cell.

# %%
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import chi2, chi2_contingency, poisson

SEED = 0          # fixed so the shuffles are reproducible
N_SHUFFLES = 500  # more shuffles = more precise p-values (slower)
ALPHA = 0.05


def find_file(name: str) -> Path:
    """Look for a parquet file on Kaggle first, then in the local repo."""
    roots = [Path("/kaggle/input"), Path("data/processed"), Path("../data/processed")]
    for root in roots:
        if root.exists():
            hits = sorted(root.rglob(name))
            if hits:
                return hits[0]
    raise FileNotFoundError(f"{name} not found under {', '.join(map(str, roots))}")


sales = pd.read_parquet(find_file("fact_sales.parquet"))
products = pd.read_parquet(find_file("dim_product.parquet"))
customers = pd.read_parquet(find_file("dim_customer.parquet"))

# Same filter as the recommender: only lines with a known product and a real
# (non-test) customer.
lines = (
    sales.merge(customers[["customer_id", "segment", "region"]], on="customer_id")
    .merge(products[["product_key", "category", "subcategory", "brand"]], on="product_key")
)

print(f"{len(lines)} order lines | {lines.order_id.nunique()} orders | "
      f"{lines.customer_id.nunique()} buying customers | "
      f"{lines.product_key.nunique()} of {len(products)} products sold")
print(f"Orders per customer: {lines.groupby('customer_id').order_id.nunique().value_counts().sort_index().to_dict()}")

# %% [markdown]
# ## Test 1: Shuffle test for customer loyalty
#
# For every customer, take every pair of order lines they bought and count how
# many pairs share the same attribute (for example the same category). A
# customer with 4 lines has 6 pairs.
#
# Then shuffle the attribute across all lines (each customer keeps the same
# number of purchases, but the pattern is destroyed) and measure again, many
# times. The p-value is the share of shuffles that score as high as or higher
# than the real data.


# %%
def same_share(groups: np.ndarray, values: np.ndarray) -> float:
    """Share of same-customer line pairs that have the same value."""
    same = total = 0
    for g in np.unique(groups):
        v = values[groups == g]
        if len(v) < 2:
            continue
        _, counts = np.unique(v, return_counts=True)
        same += (counts * (counts - 1) // 2).sum()   # pairs inside each value
        total += len(v) * (len(v) - 1) // 2          # all pairs for this customer
    return same / total if total else 0.0


rng = np.random.default_rng(SEED)
groups = lines["customer_id"].to_numpy()
shuffle_results, shuffle_draws = [], {}

for col in ["category", "subcategory", "brand"]:
    values = lines[col].astype(str).to_numpy()
    observed = same_share(groups, values)
    shuffled = np.array([same_share(groups, rng.permutation(values)) for _ in range(N_SHUFFLES)])
    p = (shuffled >= observed).mean()
    shuffle_draws[col] = (observed, shuffled)
    shuffle_results.append({
        "attribute": col,
        "real_data": round(observed, 3),
        "chance_(shuffled)": round(shuffled.mean(), 3),
        "p_value": round(p, 3),
        "pattern?": "yes" if p < ALPHA else "no",
    })

shuffle_table = pd.DataFrame(shuffle_results)
print(shuffle_table.to_string(index=False))

# %%
fig, axes = plt.subplots(1, 3, figsize=(15, 4))
for ax, (col, (observed, shuffled)) in zip(axes, shuffle_draws.items()):
    ax.hist(shuffled, bins=30, color="#9aa5b1")
    ax.axvline(observed, color="#d64545", linewidth=2, label=f"real data = {observed:.3f}")
    ax.set_title(f"Same-{col} pairs: {N_SHUFFLES} shuffles")
    ax.set_xlabel(f"share of pairs with the same {col}")
    ax.legend()
axes[0].set_ylabel("number of shuffles")
plt.tight_layout()
plt.show()
# If the red line sits inside the grey hill, the real data looks like chance.

# %% [markdown]
# ## Test 2: Chi-square test for segment and region preferences
#
# Count order lines in a segment × category table (and region × category).
# The chi-square test measures how far the table is from "every group buys the
# same mix of categories". With small counts the classic chi-square p-value
# is approximate, so a shuffle version of the same test is also reported, and
# Cramér's V gives the strength of the link (0 = none, 1 = perfect).


# %%
def cramers_v(table: pd.DataFrame, stat: float) -> float:
    n = table.to_numpy().sum()
    k = min(table.shape) - 1
    return float(np.sqrt(stat / (n * k))) if k > 0 else 0.0


chi_results = []
for group_col in ["segment", "region"]:
    table = pd.crosstab(lines[group_col], lines["category"])
    stat, p, dof, expected = chi2_contingency(table)

    # Shuffle version: break any link between group and category, recompute.
    cats = lines["category"].to_numpy()
    grp = lines[group_col].to_numpy()
    perm_stats = np.array([
        chi2_contingency(pd.crosstab(grp, rng.permutation(cats)))[0] for _ in range(N_SHUFFLES)
    ])
    p_perm = (perm_stats >= stat).mean()

    chi_results.append({
        "comparison": f"{group_col} x category",
        "chi2": round(stat, 1),
        "dof": dof,
        "p_value": round(p, 3),
        "p_value_(shuffle)": round(p_perm, 3),
        "cramers_v": round(cramers_v(table, stat), 3),
        "cells_expected_<5": f"{(expected < 5).mean():.0%}",
        "pattern?": "yes" if min(p, p_perm) < ALPHA else "no",
    })
    print(f"\n{group_col} x category (order lines)")
    print(table.to_string())

chi_table = pd.DataFrame(chi_results)
print()
print(chi_table.to_string(index=False))

# %%
fig, axes = plt.subplots(1, 2, figsize=(14, 4))
for ax, group_col in zip(axes, ["segment", "region"]):
    table = pd.crosstab(lines[group_col], lines["category"], normalize="index")
    im = ax.imshow(table.to_numpy(), cmap="Blues", vmin=0, vmax=table.to_numpy().max())
    ax.set_xticks(range(table.shape[1]), table.columns, rotation=30, ha="right")
    ax.set_yticks(range(table.shape[0]), table.index)
    for i in range(table.shape[0]):
        for j in range(table.shape[1]):
            ax.text(j, i, f"{table.iat[i, j]:.0%}", ha="center", va="center", fontsize=8)
    ax.set_title(f"Category mix by {group_col} (row %)")
    fig.colorbar(im, ax=ax, fraction=0.03)
plt.tight_layout()
plt.show()
# Similar colours down each column mean every group buys about the same mix.

# %% [markdown]
# ## Test 3: Dispersion test for product popularity
#
# If every product were equally likely to be bought, the number of order lines
# per product would follow a Poisson distribution, whose variance equals its
# mean. The index of dispersion (variance ÷ mean) is then about 1, and
# (n − 1) × index follows a chi-square distribution with n − 1 degrees of
# freedom. A large index with a small p-value means real best-sellers exist.

# %%
counts = (
    lines.groupby("product_key").size()
    .reindex(products["product_key"], fill_value=0)  # include products never sold
)
n, mean, var = len(counts), counts.mean(), counts.var(ddof=1)
dispersion = var / mean
stat = (n - 1) * dispersion
p_disp = chi2.sf(stat, df=n - 1)  # upper tail: more spread than chance

print(f"Products: {n} | lines per product: min {counts.min()}, median {counts.median():.0f}, "
      f"max {counts.max()}, mean {mean:.2f}, variance {var:.2f}")
print(f"Index of dispersion = {dispersion:.2f} (~1 means equal popularity)")
print(f"p-value (more spread than chance) = {p_disp:.3f} -> "
      f"pattern? {'yes' if p_disp < ALPHA else 'no'}")

# %%
k = np.arange(counts.max() + 1)
expected = n * poisson.pmf(k, mean)
observed = counts.value_counts().reindex(k, fill_value=0)

plt.figure(figsize=(8, 4))
plt.bar(k - 0.2, observed, width=0.4, color="#4a7fc1", label="real products")
plt.bar(k + 0.2, expected, width=0.4, color="#9aa5b1", label="if all equally popular (Poisson)")
plt.xlabel("order lines per product")
plt.ylabel("number of products")
plt.title("Product popularity vs equal-popularity chance")
plt.legend()
plt.tight_layout()
plt.show()

# %% [markdown]
# ## Summary

# %%
summary = pd.DataFrame(
    [{"test": f"Shuffle: same {r['attribute']}", "p_value": r["p_value"], "pattern?": r["pattern?"]}
     for r in shuffle_results]
    + [{"test": f"Chi-square: {r['comparison']}", "p_value": r["p_value"], "pattern?": r["pattern?"]}
       for r in chi_results]
    + [{"test": "Dispersion: product popularity", "p_value": round(p_disp, 3),
        "pattern?": "yes" if p_disp < ALPHA else "no"}]
)
print(summary.to_string(index=False))

if (summary["pattern?"] == "no").all():
    print("\nNo detectable buying pattern: a recommender should not be expected to beat "
          "random picks on this data. With few order lines a weak pattern could still go "
          "undetected, but it would be too weak to recommend from.")
else:
    print("\nAt least one pattern was detected: the matching recommender signal has "
          "something to learn from. Check it with a time-split backtest.")
