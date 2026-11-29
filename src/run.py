"""Run the validation from the committed data.

    python -m src.run development     # everything exploratory, 2007-2016
    python -m src.run holdout         # 2017-2025, run once

The development run can be repeated as often as needed. The holdout run
refuses to start if its results already exist, because section 4 of the
protocol says it is run once. The only exception the protocol allows is a
genuine code defect, and then both runs are logged in section 13 and both
sets of numbers are reported. To rerun after such a defect, delete the
results folder by hand and log the reason first.

Results are written as CSV files to results/development/ and
results/holdout/.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from src import backtest as bt
from src import metrics

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"

SAMPLES = {
    "development": ("2007-05-01", "2016-12-31"),
    "holdout": ("2017-01-01", "2025-12-31"),
}
SUBPERIODS = [2018, 2020, 2022]
COST_RATES = [0.0001, 0.0005, 0.0015]
ESTIMATORS = ["sample", "ewma", "ledoit_wolf"]


def load():
    prices = pd.read_csv(DATA / "prices.csv", index_col=0, parse_dates=True)
    returns = prices.pct_change().dropna(how="all")
    rates = pd.read_csv(DATA / "rates.csv", index_col=0, parse_dates=True).iloc[:, 0]
    rf_daily = rates.reindex(returns.index).ffill() / metrics.DAYS
    return returns, rf_daily


def strategies(tickers):
    return {
        "ERC": bt.erc_strategy,
        "Inverse volatility": bt.inverse_vol_strategy,
        "Equal weight": bt.equal_weight_strategy,
        "Minimum variance": bt.min_variance_strategy,
        "60/40": bt.fixed_strategy({"SPY": 0.6, "IEF": 0.4}, tickers),
    }


def main(sample: str) -> None:
    if sample not in SAMPLES:
        sys.exit("usage: python -m src.run development|holdout")
    out = RESULTS / sample
    if sample == "holdout" and out.exists():
        sys.exit("results/holdout already exists. The holdout is run once (PROTOCOL.md §4).")
    out.mkdir(parents=True, exist_ok=True)

    returns, rf = load()
    start, end = SAMPLES[sample]
    tickers = list(returns.columns)

    # base case for every strategy, at the three cost rates
    perf_rows, sub_rows, base = [], [], {}
    for cost in COST_RATES:
        for name, strat in strategies(tickers).items():
            res = bt.run_backtest(returns, strat, start, end, name, cost_rate=cost)
            row = metrics.performance(res, rf)
            row["cost_bps"] = cost * 1e4
            perf_rows.append(row)
            if cost == bt.BASE_COST:
                base[name] = res
                for year in SUBPERIODS:
                    if res.returns.index.year.isin([year]).any():
                        sub_rows.append(metrics.subperiod(res, year))
    pd.DataFrame(perf_rows).to_csv(out / "performance.csv", index=False)
    if sub_rows:
        pd.DataFrame(sub_rows).to_csv(out / "subperiods.csv", index=False)

    # the model's own claim and the running checks, base case
    claims = metrics.claim_table(returns, base["ERC"])
    claims.to_csv(out / "erc_claims.csv")
    base["ERC"].targets.to_csv(out / "erc_weights.csv")
    pd.DataFrame({name: res.returns for name, res in base.items()}).to_csv(out / "daily_returns.csv")

    # reduced sensitivity grid: the three estimators, development only
    if sample == "development":
        grid_rows, weights = [], {}
        for est in ESTIMATORS:
            res = bt.run_backtest(returns, bt.erc_strategy, start, end, f"ERC {est}", estimator=est)
            grid_rows.append({**metrics.performance(res, rf), "estimator": est})
            weights[est] = res.targets
        pd.DataFrame(grid_rows).to_csv(out / "estimator_grid.csv", index=False)
        diffs = {f"{a} vs {b}": (weights[a] - weights[b]).abs().sum(axis=1) / 2
                 for a, b in [("sample", "ewma"), ("sample", "ledoit_wolf"), ("ewma", "ledoit_wolf")]}
        pd.DataFrame(diffs).to_csv(out / "estimator_weight_distance.csv")

    print_summary(sample, perf_rows, claims, base)


def print_summary(sample, perf_rows, claims, base):
    print(f"\n=== {sample.upper()} ===")
    perf = pd.DataFrame(perf_rows)
    perf = perf[perf["cost_bps"] == 5].set_index("strategy")
    cols = ["ann_return", "ann_vol", "sharpe", "max_drawdown", "ann_turnover", "cost_drag_bps"]
    print(perf[cols].round(4).to_string())
    print()
    print("Holding periods:                ", len(claims))
    print("Check 5 ordering failures:      ", int((~claims["ordering_ok"]).sum()))
    print("SQP stopped on the boundary:    ", int(claims["sqp_boundary"].sum()))
    print("ERC solver failures:            ", len(base["ERC"].solver_failures))
    print("Ex-ante Gini, max:              ", f"{claims['exante_gini'].max():.2e}")
    print("Realized Gini, median / p90:    ",
          f"{claims['realized_gini'].median():.3f} / {claims['realized_gini'].quantile(0.9):.3f}")
    print("Noise floor Gini, median:       ", f"{claims['noise_floor_gini'].median():.3f}"
          f"  (normal version: {claims['noise_floor_gini_normal'].median():.3f})")
    print("Periods above their noise floor:", int((claims["realized_gini"] > claims["noise_floor_gini"]).sum()))
    print("Periods with a negative share:  ", int(claims["negative_shares"].sum()))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
