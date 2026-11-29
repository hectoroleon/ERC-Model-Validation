"""Covariance estimators, section 7 of PROTOCOL.md.

Three estimators, all computed on a window of daily simple returns and
returned in daily units. The ERC weights do not depend on the scale of the
matrix, so nothing is annualized here.

* sample: the usual unbiased sample covariance
* ewma: RiskMetrics exponential weighting with lambda 0.94, taken unchanged
  from the 1996 Technical Document. RiskMetrics assumes a zero daily mean,
  and so does this implementation.
* ledoit_wolf: shrinkage toward a scaled identity, following Ledoit and Wolf
  (2004), "A well-conditioned estimator for large-dimensional covariance
  matrices". The shrinkage intensity is estimated from the data with their
  closed form.

All three take a (T x n) numpy array and return an (n x n) numpy array.
"""

from __future__ import annotations

import numpy as np

RISKMETRICS_LAMBDA = 0.94


def sample(returns: np.ndarray) -> np.ndarray:
    x = np.asarray(returns, dtype=float)
    x = x - x.mean(axis=0)
    return x.T @ x / (len(x) - 1)


def ewma(returns: np.ndarray, lam: float = RISKMETRICS_LAMBDA) -> np.ndarray:
    """Exponentially weighted covariance with a zero mean.

    The most recent observation gets weight (1 - lam), the one before it
    (1 - lam) lam, and so on. The weights are renormalized to add up to one
    over the window, so a finite window does not shrink the estimate.
    """
    x = np.asarray(returns, dtype=float)
    t = len(x)
    w = (1 - lam) * lam ** np.arange(t - 1, -1, -1)   # oldest first
    w = w / w.sum()
    return (x * w[:, None]).T @ x


def ledoit_wolf(returns: np.ndarray) -> np.ndarray:
    """Ledoit-Wolf (2004) shrinkage toward mu * I.

    With S the sample covariance (divided by T, as in the paper), the target
    is F = mu I with mu = trace(S) / n, and the estimate is
    (1 - delta) S + delta F, where

        d2 = ||S - F||^2 / n
        b2 = min(d2, (1 / T^2) sum_t ||x_t x_t' - S||^2 / n)
        delta = b2 / d2

    using the Frobenius norm. Equations (14) to (17) of the paper.
    """
    x = np.asarray(returns, dtype=float)
    t, n = x.shape
    x = x - x.mean(axis=0)
    s = x.T @ x / t
    mu = np.trace(s) / n
    f = mu * np.eye(n)
    d2 = np.sum((s - f) ** 2) / n
    # sum over t of ||x_t x_t' - S||_F^2, computed without building T matrices
    sq = np.sum(x**2, axis=1)                         # ||x_t||^2
    term = np.sum(sq**2) - 2 * np.sum((x @ s) * x) + t * np.sum(s**2)
    b2 = min(d2, term / t**2 / n)
    delta = 0.0 if d2 == 0 else b2 / d2
    return (1 - delta) * s + delta * f


ESTIMATORS = {"sample": sample, "ewma": ewma, "ledoit_wolf": ledoit_wolf}
