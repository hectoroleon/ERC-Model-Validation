"""Checks on the backtest engine and the covariance estimators.

These use synthetic data only. They check the mechanics the protocol fixes
in sections 5 and 6, so that a result cannot come from a bookkeeping error.
"""

import numpy as np
import pandas as pd

from src import backtest as bt
from src import covariance as cv

RNG = np.random.default_rng(42)


def synthetic_returns(days=800, n=4):
    idx = pd.bdate_range("2010-01-01", periods=days)
    vols = np.array([0.005, 0.01, 0.015, 0.02])[:n]
    data = RNG.normal(0.0002, vols, size=(days, n))
    return pd.DataFrame(data, index=idx, columns=[f"A{i}" for i in range(n)])


def test_trades_one_day_after_the_month_end():
    r = synthetic_returns()
    res = bt.run_backtest(r, bt.equal_weight_strategy, "2011-01-01", "2012-12-31", "EW")
    for trade_day, est_day in zip(res.targets.index, res.rebalance_dates):
        assert r.index.get_loc(trade_day) == r.index.get_loc(est_day) + 1
        assert est_day == r.index[(r.index.year == est_day.year) & (r.index.month == est_day.month)].max()


def test_buy_and_hold_between_rebalances_matches_a_manual_calculation():
    r = synthetic_returns()
    res = bt.run_backtest(r, bt.equal_weight_strategy, "2011-01-01", "2011-03-31", "EW", cost_rate=0.0)
    first, second = res.targets.index[:2]
    held = r.loc[(r.index > first) & (r.index <= second)]
    expected = (1 + held).prod().mean() - 1           # equal weight bought at `first`
    got = (1 + res.returns.loc[held.index]).prod() - 1
    assert np.isclose(got, expected, atol=1e-12)


def test_turnover_is_measured_from_drifted_weights():
    r = synthetic_returns()
    res = bt.run_backtest(r, bt.equal_weight_strategy, "2011-01-01", "2011-06-30", "EW", cost_rate=0.0)
    first, second = res.targets.index[:2]
    held = r.loc[(r.index > first) & (r.index <= second)]
    grown = (1 + held).prod().to_numpy() / 4
    drifted = grown / grown.sum()
    assert np.isclose(res.turnover.loc[second], np.abs(0.25 - drifted).sum())
    assert res.turnover.loc[second] > 0          # targets are equal, drift is not


def test_costs_are_rate_times_turnover():
    r = synthetic_returns()
    free = bt.run_backtest(r, bt.inverse_vol_strategy, "2011-01-01", "2012-12-31", "IV", cost_rate=0.0)
    paid = bt.run_backtest(r, bt.inverse_vol_strategy, "2011-01-01", "2012-12-31", "IV", cost_rate=0.001)
    for day, traded in paid.turnover.items():
        expected = (1 + free.returns.loc[day]) * (1 - 0.001 * traded) - 1
        assert np.isclose(paid.returns.loc[day], expected, atol=1e-12)


def test_estimation_window_ends_on_the_month_end():
    r = synthetic_returns()
    seen = []

    def spy(cov):
        seen.append(cov.copy())
        return np.full(cov.shape[0], 1 / cov.shape[0])

    res = bt.run_backtest(r, spy, "2011-01-01", "2011-02-28", "spy")
    est_pos = r.index.get_loc(res.rebalance_dates[0])
    expected = cv.sample(r.to_numpy()[est_pos - 251: est_pos + 1])
    assert np.allclose(seen[0], expected)


def test_ewma_puts_more_weight_on_recent_returns():
    x = np.zeros((252, 2))
    x[-1] = [0.05, -0.05]
    assert cv.ewma(x)[0, 0] > cv.sample(x)[0, 0]


def test_ledoit_wolf_shrinks_toward_the_identity_and_stays_positive_definite():
    x = RNG.normal(size=(60, 9)) * 0.01
    s, lw = cv.sample(x), cv.ledoit_wolf(x)
    assert np.linalg.cond(lw) < np.linalg.cond(s)
    assert np.all(np.linalg.eigvalsh(lw) > 0)


def test_last_holding_period_stops_where_the_backtest_stops():
    from src import metrics
    r = synthetic_returns(days=900)
    res = bt.run_backtest(r, bt.erc_strategy, "2011-01-01", "2011-12-31", "ERC")
    claims = metrics.claim_table(r, res)
    # the data continues after 2011, so a leak would compute the last noise
    # floor over hundreds of days, which drives it close to zero
    assert claims.index[-1] == res.targets.index[-1]
    assert claims["noise_floor_gini"].iloc[-1] > 0.05
