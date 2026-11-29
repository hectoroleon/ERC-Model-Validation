"""Monthly rebalancing backtest, sections 5 and 6 of PROTOCOL.md.

The rules, all fixed in the protocol:

* rebalance on the last trading day of each month
* estimate the covariance from the 252 daily returns up to and including
  the rebalance date
* the new weights take effect at the close of the next trading day, so the
  portfolio never trades on information from the same close
* between rebalances the portfolio holds shares, so the weights drift with
  prices, and turnover is measured from the drifted weights to the target
* the cost at each trade is the rate times the sum of absolute weight
  changes, and every strategy pays it, benchmarks included
* if the ERC solver fails, the previous target is carried forward and the
  date is logged

A strategy is a function that takes a covariance matrix (n x n, daily units)
and returns target weights. The backtest knows nothing else about it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd

from src import erc
from src.covariance import ESTIMATORS

WINDOW = 252
BASE_COST = 0.0005          # 5 basis points per unit of notional traded

Strategy = Callable[[np.ndarray], np.ndarray]


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

class SolverFailure(Exception):
    pass


def erc_strategy(cov: np.ndarray) -> np.ndarray:
    result = erc.solve_erc_barrier(cov)
    if not result.converged:
        raise SolverFailure("barrier solver did not converge")
    return result.weights


def inverse_vol_strategy(cov: np.ndarray) -> np.ndarray:
    return erc.inverse_volatility(cov)


def equal_weight_strategy(cov: np.ndarray) -> np.ndarray:
    return erc.equal_weight(cov.shape[0])


def min_variance_strategy(cov: np.ndarray) -> np.ndarray:
    return erc.minimum_variance(cov)


def fixed_strategy(weights: dict[str, float], tickers: list[str]) -> Strategy:
    w = np.array([weights.get(t, 0.0) for t in tickers], dtype=float)
    w = w / w.sum()
    return lambda cov: w.copy()


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

@dataclass
class BacktestResult:
    name: str
    returns: pd.Series                   # daily net returns
    gross_returns: pd.Series             # daily returns before costs
    turnover: pd.Series                  # one value per trade date
    targets: pd.DataFrame                # target weights, indexed by trade date
    rebalance_dates: list                # estimation dates
    solver_failures: list = field(default_factory=list)


def month_end_dates(index: pd.DatetimeIndex) -> list:
    """Last trading day of each calendar month in the index."""
    s = pd.Series(index, index=index)
    return list(s.groupby([index.year, index.month]).max())


def run_backtest(
    returns: pd.DataFrame,
    strategy: Strategy,
    start: str,
    end: str,
    name: str,
    estimator: str = "sample",
    window: int = WINDOW,
    cost_rate: float = BASE_COST,
) -> BacktestResult:
    """Run one strategy over [start, end].

    `returns` holds daily simple returns for the whole sample, so that the
    first estimation window can reach back before `start`. Rebalance dates
    are month ends from the last month end before `start` up to `end`, and
    only those with a full window of history are used.
    """
    estimate = ESTIMATORS[estimator]
    idx = returns.index
    start_ts, end_ts = pd.Timestamp(start), pd.Timestamp(end)

    all_month_ends = month_end_dates(idx)
    before = [d for d in all_month_ends if d < start_ts]
    inside = [d for d in all_month_ends if start_ts <= d <= end_ts]
    candidates = ([before[-1]] if before else []) + inside
    rebalance_dates = [d for d in candidates if idx.get_loc(d) + 1 >= window]

    # each estimation date trades at the close of the next trading day
    trade_map = {}
    for d in rebalance_dates:
        pos = idx.get_loc(d)
        if pos + 1 < len(idx) and idx[pos + 1] <= end_ts:
            trade_map[idx[pos + 1]] = d

    r = returns.to_numpy()
    n = r.shape[1]
    weights = np.zeros(n)            # start in cash
    previous_target = None
    net, gross, turnover, targets, failures = {}, {}, {}, {}, []

    first_trade = min(trade_map) if trade_map else None
    for t in range(len(idx)):
        day = idx[t]
        if first_trade is None or day < first_trade or day > end_ts:
            continue

        # 1. hold yesterday's shares through today's return
        if weights.sum() > 0:
            day_ret = float(weights @ r[t])
            weights = weights * (1 + r[t]) / (1 + day_ret)
        else:
            day_ret = 0.0
        cost = 0.0

        # 2. trade at today's close if yesterday was an estimation date
        if day in trade_map:
            est_pos = idx.get_loc(trade_map[day])
            window_returns = r[est_pos - window + 1: est_pos + 1]
            cov = estimate(window_returns)
            try:
                target = strategy(cov)
            except SolverFailure:
                failures.append(trade_map[day])
                target = previous_target if previous_target is not None else erc.equal_weight(n)
            traded = float(np.abs(target - weights).sum())
            cost = cost_rate * traded
            turnover[day] = traded
            targets[day] = target
            previous_target = target
            weights = target.copy()

        if day > first_trade:            # the first trade day only buys
            gross[day] = day_ret
        net[day] = (1 + day_ret) * (1 - cost) - 1 if day > first_trade else -cost

    tickers = list(returns.columns)
    return BacktestResult(
        name=name,
        returns=pd.Series(net, name=name),
        gross_returns=pd.Series(gross, name=name),
        turnover=pd.Series(turnover, name=name),
        targets=pd.DataFrame.from_dict(targets, orient="index", columns=tickers),
        rebalance_dates=rebalance_dates,
        solver_failures=failures,
    )
