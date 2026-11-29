"""The Equal Risk Contribution portfolio and the quantities around it.

Covers sections 8, 9 and 10 of PROTOCOL.md. Everything here is written from
Maillard, Roncalli and Teïletche (2009), working paper version:

* risk contributions and their shares, the quantity the model equalizes
* two independent ERC solvers, one for each formulation in the paper
    - solve_erc_sqp: the non-convex least-squares problem of equation (6)
    - solve_erc_barrier: the convex log-barrier problem of equation (7)
* the benchmarks of section 8: inverse volatility, equal weight and the
  long-only minimum variance portfolio
* the concentration measures of Appendix A.4: Gini and Herfindahl

Inputs are covariance matrices as numpy arrays. Weights are numpy arrays that
sum to one. Nothing here reads data or knows about dates.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize


# ---------------------------------------------------------------------------
# Risk contributions
# ---------------------------------------------------------------------------

def portfolio_volatility(weights: np.ndarray, cov: np.ndarray) -> float:
    """sigma(x) = sqrt(x' Sigma x)."""
    w = np.asarray(weights, dtype=float)
    return float(np.sqrt(w @ cov @ w))


def marginal_risk(weights: np.ndarray, cov: np.ndarray) -> np.ndarray:
    """d sigma / d x_i = (Sigma x)_i / sigma(x)."""
    w = np.asarray(weights, dtype=float)
    return cov @ w / portfolio_volatility(w, cov)


def risk_contributions(weights: np.ndarray, cov: np.ndarray) -> np.ndarray:
    """sigma_i(x) = x_i (Sigma x)_i / sigma(x). They add up to sigma(x)."""
    w = np.asarray(weights, dtype=float)
    return w * marginal_risk(w, cov)


def risk_shares(weights: np.ndarray, cov: np.ndarray) -> np.ndarray:
    """Risk contributions as fractions of total volatility. They add up to one."""
    w = np.asarray(weights, dtype=float)
    product = w * (cov @ w)
    return product / product.sum()


def betas(weights: np.ndarray, cov: np.ndarray) -> np.ndarray:
    """beta_i = (Sigma x)_i / (x' Sigma x), the beta of each asset to the portfolio."""
    w = np.asarray(weights, dtype=float)
    return cov @ w / (w @ cov @ w)


# ---------------------------------------------------------------------------
# Solvers
# ---------------------------------------------------------------------------

@dataclass
class SolverResult:
    weights: np.ndarray
    converged: bool
    iterations: int
    max_share_gap: float   # largest |share_i - 1/n| at the solution


def _check_cov(cov: np.ndarray) -> np.ndarray:
    cov = np.asarray(cov, dtype=float)
    if cov.ndim != 2 or cov.shape[0] != cov.shape[1]:
        raise ValueError("covariance matrix must be square")
    if not np.allclose(cov, cov.T, atol=1e-12):
        raise ValueError("covariance matrix must be symmetric")
    return cov


def _result(weights: np.ndarray, cov: np.ndarray, converged: bool, iterations: int) -> SolverResult:
    n = len(weights)
    gap = float(np.max(np.abs(risk_shares(weights, cov) - 1.0 / n)))
    return SolverResult(weights, converged, iterations, gap)


def solve_erc_barrier(cov: np.ndarray, tol: float = 1e-11, max_iter: int = 100) -> SolverResult:
    """Equation (7): the convex formulation.

    The paper writes it as min sqrt(y' Sigma y) subject to sum(ln y_i) >= c and
    y >= 0, and then rescales y to sum to one. The Lagrangian of that problem
    has the same minimizer, up to scale, as the unconstrained strictly convex
    function

        f(y) = 1/2 y' Sigma y - sum(ln y_i),

    whose first-order condition y_i (Sigma y)_i = 1 for every i is exactly the
    equal risk contribution condition. For a positive definite Sigma the
    solution is unique. It is found here with Newton's method and a
    backtracking line search that keeps y strictly positive.
    """
    cov = _check_cov(cov)
    n = cov.shape[0]
    y = 1.0 / np.sqrt(np.diag(cov))          # start from inverse volatility
    y = y / np.sqrt(y @ cov @ y) * np.sqrt(n)  # scale so that y' Sigma y = n

    def f(v: np.ndarray) -> float:
        return 0.5 * v @ cov @ v - np.sum(np.log(v))

    converged = False
    for iteration in range(1, max_iter + 1):
        grad = cov @ y - 1.0 / y
        hess = cov + np.diag(1.0 / y**2)
        step = np.linalg.solve(hess, grad)
        decrement = float(grad @ step)        # Newton decrement squared
        if np.max(np.abs(y * (cov @ y) - 1.0)) < tol:
            converged = True                  # y_i (Sigma y)_i = 1 for every i
            break
        t = 1.0
        while np.any(y - t * step <= 0):
            t *= 0.5
        if decrement > 1e-8:
            # damped phase: backtracking on f. Close to the solution the
            # differences in f fall below rounding error, so the line search
            # is switched off and full Newton steps converge quadratically.
            while f(y - t * step) > f(y) - 0.25 * t * decrement and t > 1e-12:
                t *= 0.5
        y = y - t * step

    weights = y / y.sum()
    return _result(weights, cov, converged, iteration)


def solve_erc_sqp(cov: np.ndarray, tol: float = 1e-16, max_iter: int = 1000) -> SolverResult:
    """Equation (6): the non-convex least-squares formulation.

        min  sum_i sum_j (x_i (Sigma x)_i - x_j (Sigma x)_j)^2
        s.t. 1'x = 1,  0 <= x <= 1

    solved with sequential quadratic programming (SLSQP), as the paper does.
    The objective is written on the vector a_i = x_i (Sigma x)_i using the
    identity sum_i sum_j (a_i - a_j)^2 = 2 n sum_i (a_i - mean(a))^2.
    The starting point is equal weight, deliberately not the barrier
    solution, so that the two solvers stay independent.
    """
    cov = _check_cov(cov)
    n = cov.shape[0]
    scale = 1.0 / np.mean(np.diag(cov))       # keeps the objective near O(1)
    s = cov * scale

    def objective(x: np.ndarray) -> float:
        a = x * (s @ x)
        return float(2 * n * np.sum((a - a.mean()) ** 2))

    def gradient(x: np.ndarray) -> np.ndarray:
        sx = s @ x
        a = x * sx
        d = a - a.mean()
        # da_i/dx_k = delta_ik (Sigma x)_i + x_i Sigma_ik ; the mean term cancels
        jac = np.diag(sx) + x[:, None] * s
        return 4 * n * (jac.T @ d)

    result = minimize(
        objective,
        x0=np.full(n, 1.0 / n),
        jac=gradient,
        method="SLSQP",
        bounds=[(0.0, 1.0)] * n,
        constraints=[{"type": "eq", "fun": lambda x: np.sum(x) - 1.0,
                      "jac": lambda x: np.ones_like(x)}],
        options={"ftol": tol, "maxiter": max_iter},
    )
    weights = np.clip(result.x, 0.0, None)
    weights = weights / weights.sum()
    return _result(weights, cov, bool(result.success), int(result.nit))


# ---------------------------------------------------------------------------
# Benchmarks, section 8
# ---------------------------------------------------------------------------

def equal_weight(n: int) -> np.ndarray:
    return np.full(n, 1.0 / n)


def inverse_volatility(cov: np.ndarray) -> np.ndarray:
    inv = 1.0 / np.sqrt(np.diag(_check_cov(cov)))
    return inv / inv.sum()


def minimum_variance(cov: np.ndarray, tol: float = 1e-14) -> np.ndarray:
    """Long-only, fully invested minimum variance portfolio."""
    cov = _check_cov(cov)
    n = cov.shape[0]
    scale = 1.0 / np.mean(np.diag(cov))
    s = cov * scale
    result = minimize(
        lambda x: float(x @ s @ x),
        x0=np.full(n, 1.0 / n),
        jac=lambda x: 2 * s @ x,
        method="SLSQP",
        bounds=[(0.0, 1.0)] * n,
        constraints=[{"type": "eq", "fun": lambda x: np.sum(x) - 1.0,
                      "jac": lambda x: np.ones_like(x)}],
        options={"ftol": tol, "maxiter": 1000},
    )
    weights = np.clip(result.x, 0.0, None)
    return weights / weights.sum()


# ---------------------------------------------------------------------------
# Concentration, Appendix A.4
# ---------------------------------------------------------------------------

def gini(shares: np.ndarray) -> float:
    """Gini index of a vector of non-negative shares. 0 means perfectly equal.

    Uses the formula on sorted values, G = sum_i (2i - n - 1) p_(i) / (n sum p),
    which is 0 for equal shares and (n-1)/n for full concentration.
    """
    p = np.sort(np.asarray(shares, dtype=float))
    n = len(p)
    i = np.arange(1, n + 1)
    return float(np.sum((2 * i - n - 1) * p) / (n * p.sum()))


def herfindahl(shares: np.ndarray) -> float:
    """Herfindahl index sum(p_i^2) of shares that add up to one. 1/n means equal."""
    p = np.asarray(shares, dtype=float)
    p = p / p.sum()
    return float(np.sum(p**2))
