"""Process verification, section 10 of PROTOCOL.md.

Each test is one row of the table in section 10. Check 5, the volatility
ordering, is also asserted at every rebalance inside the backtest, because
Appendix A.3 proves it in general and a single example is not enough.

Run from the repository root:

    pytest
"""

import numpy as np
import pytest

from src.erc import (
    betas,
    equal_weight,
    inverse_volatility,
    minimum_variance,
    portfolio_volatility,
    risk_contributions,
    risk_shares,
    solve_erc_barrier,
    solve_erc_sqp,
)

SOLVERS = [solve_erc_barrier, solve_erc_sqp]
RNG = np.random.default_rng(42)


def cov_from(vols, corr):
    vols = np.asarray(vols, dtype=float)
    return np.outer(vols, vols) * np.asarray(corr, dtype=float)


def constant_corr(n, rho):
    c = np.full((n, n), rho)
    np.fill_diagonal(c, 1.0)
    return c


def random_cov(n, rng=RNG):
    """A random positive definite covariance with realistic volatilities."""
    a = rng.normal(size=(n, 2 * n))
    c = a @ a.T
    d = np.sqrt(np.diag(c))
    corr = c / np.outer(d, d)
    vols = rng.uniform(0.03, 0.35, size=n)
    return cov_from(vols, corr)


# --- Check 0: the published example, section 4.1 ---------------------------

@pytest.mark.parametrize("solver", SOLVERS)
@pytest.mark.parametrize("rho", [0.0, 0.3, 0.5, 0.8])
def test_check0_published_example(solver, rho):
    cov = cov_from([0.10, 0.20, 0.30, 0.40], constant_corr(4, rho))
    w = solver(cov).weights
    # printed to two significant figures in the paper
    np.testing.assert_allclose(w, [0.48, 0.24, 0.16, 0.12], atol=0.005)


# --- Check 1: constant correlation gives inverse volatility, eq. (3) --------

@pytest.mark.parametrize("solver", SOLVERS)
def test_check1_constant_correlation(solver):
    vols = RNG.uniform(0.05, 0.40, size=7)
    for rho in [-0.1, 0.0, 0.25, 0.6, 0.9]:
        cov = cov_from(vols, constant_corr(7, rho))
        np.testing.assert_allclose(solver(cov).weights, inverse_volatility(cov), atol=1e-8)


# --- Check 2: equal volatilities, eq. (4) ----------------------------------

@pytest.mark.parametrize("solver", SOLVERS)
def test_check2_equal_volatilities(solver):
    corr = random_cov(6)
    d = np.sqrt(np.diag(corr))
    corr = corr / np.outer(d, d)
    cov = cov_from(np.full(6, 0.2), corr)
    w = solver(cov).weights
    # x_i is proportional to 1 / sum_k x_k rho_ik
    implied = 1.0 / (corr @ w)
    np.testing.assert_allclose(w, implied / implied.sum(), atol=1e-8)


# --- Check 3: weights proportional to the inverse of beta, eq. (5) ----------

@pytest.mark.parametrize("solver", SOLVERS)
def test_check3_inverse_beta(solver):
    cov = random_cov(9)
    w = solver(cov).weights
    b = betas(w, cov)
    np.testing.assert_allclose(w, (1 / b) / np.sum(1 / b), atol=1e-8)


# --- Check 4: two assets, closed form, section 3.1 --------------------------

@pytest.mark.parametrize("solver", SOLVERS)
@pytest.mark.parametrize("rho", [-0.9, -0.3, 0.0, 0.4, 0.95])
def test_check4_two_assets(solver, rho):
    s1, s2 = 0.12, 0.31
    cov = cov_from([s1, s2], [[1, rho], [rho, 1]])
    expected = np.array([1 / s1, 1 / s2]) / (1 / s1 + 1 / s2)
    np.testing.assert_allclose(solver(cov).weights, expected, atol=1e-8)


# --- Check 5: minimum variance <= ERC <= equal weight, Appendix A.3 ---------

def test_check5_volatility_ordering():
    for _ in range(50):
        n = int(RNG.integers(3, 10))
        cov = random_cov(n)
        erc = solve_erc_barrier(cov).weights
        mv = minimum_variance(cov)
        ew = equal_weight(n)
        v_mv, v_erc, v_ew = (portfolio_volatility(w, cov) for w in (mv, erc, ew))
        assert v_mv <= v_erc + 1e-10
        assert v_erc <= v_ew + 1e-10


# --- Check 6: both solvers agree and contributions are equal ----------------
#
# The barrier problem (7) is convex and has a unique solution, so it must reach
# equal contributions every time. The least-squares problem (6) is not convex.
# Started from equal weight, SLSQP sometimes stops at a boundary point where
# one or more weights are exactly zero and the remaining assets share the risk
# equally, and it reports success there. The tests below pin that behaviour
# down instead of hiding it: every disagreement must be of that kind, and the
# rate at which it happens is reported as a conceptual soundness finding.

def test_check6a_barrier_reaches_equal_contributions():
    for _ in range(200):
        n = int(RNG.integers(2, 12))
        cov = random_cov(n)
        a = solve_erc_barrier(cov)
        assert a.converged
        np.testing.assert_allclose(risk_shares(a.weights, cov), 1 / n, atol=1e-10)


def test_check6b_solvers_agree_or_sqp_stops_on_the_boundary():
    disagreements = 0
    for _ in range(200):
        n = int(RNG.integers(2, 12))
        cov = random_cov(n)
        a, b = solve_erc_barrier(cov), solve_erc_sqp(cov)
        if np.max(np.abs(a.weights - b.weights)) < 1e-6:
            continue
        disagreements += 1
        # every disagreement is a boundary point with at least one zero weight
        assert np.any(b.weights < 1e-8)
        # and the barrier solution, which is unique, has no zero weight
        assert np.all(a.weights > 1e-8)
    assert disagreements < 40   # a sanity bound, the observed rate is about 4%


def test_risk_contributions_add_up():
    cov = random_cov(9)
    w = RNG.dirichlet(np.ones(9))
    assert np.isclose(risk_contributions(w, cov).sum(), portfolio_volatility(w, cov))


# --- Check 7: scale and permutation invariance ------------------------------

@pytest.mark.parametrize("solver", SOLVERS)
def test_check7_invariance(solver):
    cov = random_cov(8)
    w = solver(cov).weights
    np.testing.assert_allclose(solver(cov * 37.5).weights, w, atol=1e-10)
    perm = RNG.permutation(8)
    w_perm = solver(cov[np.ix_(perm, perm)]).weights
    np.testing.assert_allclose(w_perm, w[perm], atol=1e-10)
