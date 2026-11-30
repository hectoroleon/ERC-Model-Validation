"""Metrics, section 9 of PROTOCOL.md, in the reduced scope of §13.

Three families:

* performance: annualized return and volatility, Sharpe ratio over the Fed
  funds rate, maximum drawdown, Calmar ratio and the 1% one-day VaR
* implementation: annualized turnover and cost drag in basis points per year
* the model's own claim: for each holding period, the risk shares of the
  target weights recomputed with that period's realized covariance, their
  Gini index, and the running checks of section 10 (the volatility ordering
  of Appendix A.3 and the agreement between the two solvers)
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src import erc
from src.backtest import BacktestResult, WINDOW
from src.covariance import ESTIMATORS

DAYS = 252
NOISE_SIMULATIONS = 200


# ---------------------------------------------------------------------------
# Performance and implementation
# ---------------------------------------------------------------------------

def max_drawdown(returns: pd.Series) -> float:
    wealth = (1 + returns).cumprod()
    return float((wealth / wealth.cummax() - 1).min())


def performance(result: BacktestResult, rf_daily: pd.Series) -> dict:
    r = result.returns
    years = len(r) / DAYS
    ann_ret = float((1 + r).prod() ** (1 / years) - 1)
    ann_vol = float(r.std(ddof=1) * np.sqrt(DAYS))
    excess = r - rf_daily.reindex(r.index).fillna(0.0)
    sharpe = float(excess.mean() / r.std(ddof=1) * np.sqrt(DAYS))
    mdd = max_drawdown(r)
    gross = result.gross_returns
    gross_ann = float((1 + gross).prod() ** (1 / (len(gross) / DAYS)) - 1)
    trades = result.turnover.iloc[1:]          # the first trade only buys in
    return {
        "strategy": result.name,
        "ann_return": ann_ret,
        "ann_vol": ann_vol,
        "sharpe": sharpe,
        "max_drawdown": mdd,
        "calmar": ann_ret / abs(mdd) if mdd < 0 else np.nan,
        "var_1pct_1d": float(-np.quantile(r, 0.01)),
        "ann_turnover": float(trades.sum() / years),
        "cost_drag_bps": (gross_ann - ann_ret) * 1e4,
        "solver_failures": len(result.solver_failures),
    }


def subperiod(result: BacktestResult, year: int) -> dict:
    r = result.returns[result.returns.index.year == year]
    return {
        "strategy": result.name,
        "year": year,
        "return": float((1 + r).prod() - 1),
        "vol": float(r.std(ddof=1) * np.sqrt(DAYS)),
        "max_drawdown": max_drawdown(r),
    }


# ---------------------------------------------------------------------------
# The model's own claim, and the running checks
# ---------------------------------------------------------------------------

def claim_table(
    returns: pd.DataFrame,
    result: BacktestResult,
    estimator: str = "sample",
    window: int = WINDOW,
) -> pd.DataFrame:
    """One row per holding period of an ERC backtest.

    For every trade date it recomputes the estimation covariance and records:

    * ordering_ok: whether vol(min variance) <= vol(ERC) <= vol(equal weight)
      holds on that covariance (check 5, Appendix A.3)
    * sqp_gap: the largest weight difference between the barrier and SQP
      solvers, and sqp_boundary, whether SQP stopped with a zero weight
    * exante_gini: Gini of the ex-ante risk shares, which should be zero
    * realized_gini and realized_max_share: the same shares recomputed with
      the realized covariance of the holding period that follows, which is
      what H1 is about
    * negative_shares: whether any realized share is negative, which can
      happen when realized correlations turn negative and makes a Gini index
      on those shares hard to read
    * noise_floor_gini: the median realized Gini that the same weights would
      show if the covariance did not change after the estimation date. It is
      simulated by drawing, with replacement, as many days as the holding
      period has from the 252 daily returns used to estimate the covariance,
      so the simulated returns keep the fat tails and the cross-correlations
      of the real data. A realized covariance from about 21 days is itself
      noisy, so the realized Gini is never zero even for a perfect model. The
      part of the realized Gini above this floor is what H1 can attribute to
      the covariance actually changing.
    * noise_floor_gini_normal: the same floor simulated from normal returns
      with the ex-ante covariance, kept for comparison, because it was the
      first version of the floor and it ignores fat tails.
    """
    rng = np.random.default_rng(42)
    estimate = ESTIMATORS[estimator]
    idx = returns.index
    r = returns.to_numpy()
    trade_dates = list(result.targets.index)
    last_pos = idx.get_loc(result.returns.index[-1])
    rows = []
    for k, day in enumerate(trade_dates):
        pos = idx.get_loc(day)
        est_pos = pos - 1
        cov = estimate(r[est_pos - window + 1: est_pos + 1])
        w = result.targets.loc[day].to_numpy()
        n = len(w)

        vols = [erc.portfolio_volatility(x, cov) for x in
                (erc.minimum_variance(cov), w, erc.equal_weight(n))]
        ordering_ok = vols[0] <= vols[1] + 1e-10 and vols[1] <= vols[2] + 1e-10

        sqp = erc.solve_erc_sqp(cov).weights
        sqp_gap = float(np.max(np.abs(sqp - w)))

        # the last holding period ends where the backtest ends, not where the data ends
        end_pos = idx.get_loc(trade_dates[k + 1]) if k + 1 < len(trade_dates) else last_pos
        held = r[pos + 1: end_pos + 1]
        if len(held) < 5:
            continue
        realized_cov = np.cov(held.T)
        shares = w * (realized_cov @ w)
        shares = shares / shares.sum()

        estimation_window = r[est_pos - window + 1: est_pos + 1]
        floor, floor_normal = [], []
        for _ in range(NOISE_SIMULATIONS):
            draw = estimation_window[rng.integers(0, window, size=len(held))]
            s = w * (np.cov(draw.T) @ w)
            floor.append(erc.gini(np.clip(s / s.sum(), 0, None)))
            sim = rng.multivariate_normal(np.zeros(n), cov, size=len(held))
            s = w * (np.cov(sim.T) @ w)
            floor_normal.append(erc.gini(np.clip(s / s.sum(), 0, None)))

        rows.append({
            "trade_date": day,
            "ordering_ok": ordering_ok,
            "sqp_gap": sqp_gap,
            "sqp_boundary": bool(np.any(sqp < 1e-8)),
            "exante_gini": erc.gini(erc.risk_shares(w, cov)),
            "realized_gini": erc.gini(np.clip(shares, 0, None)),
            "noise_floor_gini": float(np.median(floor)),
            "noise_floor_gini_normal": float(np.median(floor_normal)),
            "realized_max_share": float(shares.max()),
            "realized_min_share": float(shares.min()),
            "negative_shares": bool(np.any(shares < 0)),
            "weight_gini": erc.gini(w),
            "weight_herfindahl": erc.herfindahl(w),
        })
    return pd.DataFrame(rows).set_index("trade_date")
