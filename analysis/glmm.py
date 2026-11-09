"""Random-intercept logistic regression, y ~ X + (1 | group), fitted by maximum likelihood with
adaptive Gauss-Hermite quadrature (as lme4's glmer with nAGQ > 1). Wald tests on the fixed effects.

statsmodels has only a Bayesian mixed logistic model, and the pre-registration asks for the
frequentist one, so this is a small, tested implementation (see test_glmm.py)."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import optimize, special, stats

GH_Z, GH_W = np.polynomial.hermite.hermgauss(30)  # nodes/weights for ∫ e^{-z²} f(z) dz


def _group_objective(u, eta0, y, g, sigma, n_groups):
    eta = eta0 + sigma * u[g]
    return np.bincount(g, y * eta - np.logaddexp(0, eta), n_groups) - u ** 2 / 2


def _group_modes(eta0, y, g, sigma, n_groups, iters=100):
    """Mode u_j and curvature of log p(y_j | u) + log φ(u) for every group. Safeguarded Newton:
    steps capped at 2 and halved until the (concave) objective does not decrease; plain Newton
    oscillates for groups far from the mode (e.g. mostly-1 groups with a very negative intercept)."""
    u = np.zeros(n_groups)
    obj = _group_objective(u, eta0, y, g, sigma, n_groups)
    for _ in range(iters):
        p = special.expit(eta0 + sigma * u[g])
        grad = sigma * np.bincount(g, y - p, n_groups) - u
        hess = sigma ** 2 * np.bincount(g, p * (1 - p), n_groups) + 1
        step = np.clip(grad / hess, -2, 2)
        for _ in range(30):
            new = _group_objective(u + step, eta0, y, g, sigma, n_groups)
            worse = new < obj - 1e-12
            if not worse.any():
                break
            step = np.where(worse, step / 2, step)
        u, obj = u + step, np.maximum(new, obj)
        if np.max(np.abs(step)) < 1e-10:
            break
    p = special.expit(eta0 + sigma * u[g])
    return u, sigma ** 2 * np.bincount(g, p * (1 - p), n_groups) + 1


def loglik(theta, X, y, g, n_groups):
    beta, sigma = theta[:-1], np.exp(theta[-1])
    eta0 = X @ beta
    u_hat, h = _group_modes(eta0, y, g, sigma, n_groups)
    s = 1 / np.sqrt(h)
    total = np.zeros(n_groups)
    terms = []
    for z, w in zip(GH_Z, GH_W):
        u = u_hat + np.sqrt(2) * s * z               # per group
        eta = eta0 + sigma * u[g]
        ll = np.bincount(g, y * eta - np.logaddexp(0, eta), n_groups)
        terms.append(np.log(w) + z ** 2 + ll - u ** 2 / 2)
    terms = np.array(terms)
    total = special.logsumexp(terms, axis=0) + np.log(np.sqrt(2) * s) - 0.5 * np.log(2 * np.pi)
    return total.sum()


def _hessian(f, x, eps=1e-4):
    n = len(x)
    H = np.zeros((n, n))
    for i in range(n):
        for j in range(i, n):
            e_i, e_j = np.eye(n)[i] * eps, np.eye(n)[j] * eps
            H[i, j] = H[j, i] = (f(x + e_i + e_j) - f(x + e_i - e_j) - f(x - e_i + e_j) + f(x - e_i - e_j)) / (4 * eps ** 2)
    return H


@dataclass
class Fit:
    names: list
    beta: np.ndarray
    sigma: float
    cov: np.ndarray          # covariance of (beta, log sigma)
    loglik: float
    n: int
    n_groups: int
    converged: bool

    def table(self):
        se = np.sqrt(np.diag(self.cov)[:-1])
        z = self.beta / se
        return pd.DataFrame({"estimate": self.beta, "se": se, "z": z, "p": 2 * stats.norm.sf(np.abs(z)),
                             "odds_ratio": np.exp(self.beta)}, index=self.names)

    def contrast(self, c):
        """Wald test of c'beta = 0 (c: dict name -> weight). Returns estimate, se, z, two-sided p."""
        v = np.array([c.get(n, 0.0) for n in self.names])
        est, se = v @ self.beta, np.sqrt(v @ self.cov[:-1, :-1] @ v)
        return {"estimate": est, "se": se, "z": est / se, "p": 2 * stats.norm.sf(abs(est / se)),
                "odds_ratio": np.exp(est), "or_ci_low": np.exp(est - 1.96 * se), "or_ci_high": np.exp(est + 1.96 * se)}

    def marginal_prob(self, x):
        """Population-averaged probability for covariate row(s) x: E_u[expit(x'beta + sigma u)]."""
        return _marginal(np.r_[self.beta, np.log(self.sigma)], np.atleast_2d(x)).mean()


def _marginal(theta, Xr):
    beta, sigma = theta[:-1], np.exp(theta[-1])
    eta = Xr @ beta
    return (GH_W[None, :] * special.expit(eta[:, None] + sigma * np.sqrt(2) * GH_Z[None, :])).sum(1) / np.sqrt(np.pi)


def marginal_diff(fit, X1, X0):
    """Difference in population-averaged probability between covariate sets X1 and X0 (averaged
    over their rows), with a delta-method standard error."""
    theta = np.r_[fit.beta, np.log(fit.sigma)]
    f = lambda t: _marginal(t, X1).mean() - _marginal(t, X0).mean()
    eps = 1e-6
    grad = np.array([(f(theta + eps * e) - f(theta - eps * e)) / (2 * eps) for e in np.eye(len(theta))])
    return f(theta), np.sqrt(grad @ fit.cov @ grad)


def fit(X: pd.DataFrame, y, groups) -> Fit:
    y = np.asarray(y, float)
    codes, uniques = pd.factorize(pd.Series(groups))
    Xa = X.to_numpy(float)
    nll = lambda t: -loglik(t, Xa, y, codes, len(uniques))
    # start from the ordinary logistic fit
    beta0 = optimize.minimize(lambda b: -(y * (Xa @ b) - np.logaddexp(0, Xa @ b)).sum(),
                              np.zeros(Xa.shape[1]), method="BFGS").x
    best = None
    for log_sigma0 in (0.0, 1.0, -1.0):
        res = optimize.minimize(nll, np.r_[beta0, log_sigma0], method="BFGS", options={"gtol": 1e-6, "maxiter": 2000})
        if best is None or res.fun < best.fun:
            best = res
    H = _hessian(nll, best.x)
    if np.exp(best.x[-1]) < 1e-3:
        # group variance at its boundary (0): no curvature in log sigma; fixed-effect SEs with
        # sigma held at 0, as lme4 reports them
        cov = np.zeros_like(H)
        cov[:-1, :-1] = np.linalg.inv(H[:-1, :-1])
    else:
        cov = np.linalg.inv(H)
    return Fit(list(X.columns), best.x[:-1], float(np.exp(best.x[-1])), cov, -best.fun, len(y), len(uniques),
               bool(best.success) or np.linalg.norm(optimize.approx_fprime(best.x, nll, 1e-6)) < 1e-3)
