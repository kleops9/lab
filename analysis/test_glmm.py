"""Checks for glmm.py: recovers known parameters on simulated data, matches ordinary logistic
regression when there is no group variance, equals brute-force integration of the likelihood, and agrees with statsmodels' Bayesian mixed GLM on slopes.
Run: .venv/bin/python analysis/test_glmm.py"""

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.genmod.bayes_mixed_glm import BinomialBayesMixedGLM

import glmm


def simulate(n_groups=300, per=12, beta=(-1.5, -0.7, 0.4), sigma=1.3, seed=1):
    rng = np.random.default_rng(seed)
    g = np.repeat(np.arange(n_groups), per)
    x1 = rng.integers(0, 2, len(g))
    x2 = rng.normal(size=len(g))
    X = pd.DataFrame({"const": 1.0, "x1": x1, "x2": x2})
    eta = X.to_numpy() @ np.array(beta) + sigma * rng.normal(size=n_groups)[g]
    y = rng.random(len(g)) < 1 / (1 + np.exp(-eta))
    return X, y.astype(int), g


def test_recovery():
    X, y, g = simulate()
    f = glmm.fit(X, y, g)
    t = f.table()
    for name, true in zip(X.columns, (-1.5, -0.7, 0.4)):
        assert abs(t.loc[name, "estimate"] - true) < 3 * t.loc[name, "se"], (name, t.loc[name].to_dict())
    assert abs(f.sigma - 1.3) < 0.3, f.sigma
    print("recovery ok:", t.estimate.round(3).to_dict(), "sigma", round(f.sigma, 3))


def test_no_group_variance():
    X, y, g = simulate(sigma=0.0, seed=2)
    f = glmm.fit(X, y, g)
    lr = sm.Logit(y, X).fit(disp=0)
    assert np.allclose(f.beta, lr.params, atol=0.03), (f.beta, lr.params.values)
    print("sigma=0 matches logistic regression:", np.round(f.beta, 3), np.round(lr.params.values, 3), "sigma", round(f.sigma, 4))


def test_quadrature_exact():
    """The adaptive quadrature equals brute-force numerical integration of the marginal likelihood."""
    from scipy import integrate, special
    X, y, g = simulate(n_groups=40, per=8, seed=4)
    Xa = X.to_numpy(float)
    for theta in (np.array([-1.0, -0.5, 0.3, np.log(1.5)]), np.array([-3.0, 1.0, 0.0, np.log(3.0)])):
        beta, sigma = theta[:-1], np.exp(theta[-1])
        exact = 0.0
        for j in range(40):
            m = g == j
            eta0, yj = Xa[m] @ beta, y[m]
            f = lambda u: np.exp((yj * (eta0 + sigma * u) - np.logaddexp(0, eta0 + sigma * u)).sum()) * np.exp(-u * u / 2) / np.sqrt(2 * np.pi)
            exact += np.log(integrate.quad(f, -12, 12, epsabs=0, epsrel=1e-12, limit=200)[0])
        approx = glmm.loglik(theta, Xa, y, g, 40)
        assert abs(exact - approx) < 1e-4, (exact, approx)
    print("quadrature matches numerical integration")


def test_slopes_vs_bayes():
    """Slopes agree with statsmodels' Bayesian mixed GLM (its MAP intercept is shrunk, so not compared)."""
    X, y, g = simulate(n_groups=150, seed=3)
    f = glmm.fit(X, y, g)
    exog_vc = pd.get_dummies(pd.Series(g)).astype(float).to_numpy()
    b = BinomialBayesMixedGLM(y, X.to_numpy(), exog_vc, np.zeros(exog_vc.shape[1], int)).fit_map()
    assert np.allclose(f.beta[1:], b.fe_mean[1:], atol=0.1), (f.beta, b.fe_mean)
    print("slopes match statsmodels BinomialBayesMixedGLM:", np.round(f.beta[1:], 3), np.round(b.fe_mean[1:], 3))


if __name__ == "__main__":
    test_recovery()
    test_no_group_variance()
    test_quadrature_exact()
    test_slopes_vs_bayes()
