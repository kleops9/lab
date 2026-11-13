"""Characterization tests for sklearn.linear_model (current behaviour)."""
import numpy as np
import pytest
import scipy.sparse as sp

from sklearn.exceptions import NotFittedError
from sklearn.linear_model import (
    LinearRegression, Ridge, RidgeCV, RidgeClassifier, Lasso, ElasticNet,
    LassoCV, LogisticRegression, LogisticRegressionCV, SGDClassifier,
    SGDRegressor, Perceptron, PassiveAggressiveClassifier,
    OrthogonalMatchingPursuit, BayesianRidge, ARDRegression, HuberRegressor,
    RANSACRegressor, TheilSenRegressor, Lars, LassoLars, lasso_path,
    lars_path, orthogonal_mp, ridge_regression, enet_path)


rng = np.random.RandomState(0)
X = rng.randn(40, 3)
COEF = np.array([1., -2., 0.5])
y = X.dot(COEF) + 3.0
yc = (X[:, 0] > 0).astype(int)


def test_linear_regression_recovers_exact_coefficients():
    m = LinearRegression().fit(X, y)
    np.testing.assert_allclose(m.coef_, COEF, atol=1e-10)
    assert m.intercept_ == pytest.approx(3.0)
    assert m.score(X, y) == pytest.approx(1.0)
    assert m.predict(X[:2]).shape == (2,)


def test_linear_regression_no_intercept_and_sparse():
    m = LinearRegression(fit_intercept=False).fit(X, y)
    assert m.intercept_ == 0.0
    ms = LinearRegression(fit_intercept=False).fit(sp.csr_matrix(X), y)
    np.testing.assert_allclose(ms.coef_, m.coef_, atol=1e-6)


def test_linear_regression_multioutput_shapes():
    Y = np.c_[y, 2 * y]
    m = LinearRegression().fit(X, Y)
    assert m.coef_.shape == (2, 3)
    assert m.intercept_.shape == (2,)
    assert m.predict(X).shape == (40, 2)


def test_predict_before_fit_raises():
    with pytest.raises(NotFittedError):
        LinearRegression().predict(X)
    with pytest.raises(NotFittedError):
        LogisticRegression().predict(X)


def test_feature_mismatch_raises():
    m = LinearRegression().fit(X, y)
    with pytest.raises(ValueError):
        m.predict(X[:, :2])


def test_ridge_shrinks_and_alpha_zero_matches_ols():
    ols = LinearRegression().fit(X, y).coef_
    r0 = Ridge(alpha=1e-12).fit(X, y).coef_
    np.testing.assert_allclose(r0, ols, atol=1e-6)
    big = Ridge(alpha=1e6).fit(X, y).coef_
    assert np.linalg.norm(big) < 1e-2 * np.linalg.norm(ols)


@pytest.mark.parametrize("solver", ["auto", "svd", "cholesky", "lsqr",
                                    "sparse_cg", "sag"])
def test_ridge_solvers_agree(solver):
    ref = Ridge(alpha=1.0, solver="cholesky").fit(X, y).coef_
    m = Ridge(alpha=1.0, solver=solver, tol=1e-10, max_iter=100000,
              random_state=0).fit(X, y)
    np.testing.assert_allclose(m.coef_, ref, atol=1e-3)


def test_ridge_unknown_solver_raises():
    with pytest.raises(ValueError):
        Ridge(solver="nope").fit(X, y)


def test_ridge_regression_function_shape():
    assert ridge_regression(X, y, alpha=1.0).shape == (3,)


def test_ridgecv_selects_alpha_from_grid():
    m = RidgeCV(alphas=[1e-3, 1., 1e3]).fit(X, y)
    assert m.alpha_ == 1e-3


def test_ridge_classifier_binary():
    m = RidgeClassifier().fit(X, yc)
    assert set(m.classes_) == {0, 1}
    assert m.coef_.shape == (1, 3)
    assert m.score(X, yc) > 0.9


def test_lasso_large_alpha_zeroes_coefficients():
    m = Lasso(alpha=100.).fit(X, y)
    assert np.all(m.coef_ == 0)
    assert m.intercept_ == pytest.approx(y.mean())


def test_lasso_sparsity_and_enet_l1_ratio_one_equals_lasso():
    l = Lasso(alpha=0.1).fit(X, y)
    e = ElasticNet(alpha=0.1, l1_ratio=1.0).fit(X, y)
    np.testing.assert_allclose(l.coef_, e.coef_)
    assert l.n_iter_ >= 1


def test_lasso_positive_constraint():
    m = Lasso(alpha=0.01, positive=True).fit(X, y)
    assert np.all(m.coef_ >= 0)


def test_lasso_sparse_input_matches_dense():
    d = Lasso(alpha=0.1).fit(X, y)
    s = Lasso(alpha=0.1).fit(sp.csc_matrix(X), y)
    np.testing.assert_allclose(d.coef_, s.coef_, atol=1e-4)


def test_lasso_path_and_enet_path_shapes():
    alphas, coefs, gaps = lasso_path(X, y, n_alphas=7)
    assert alphas.shape == (7,)
    assert coefs.shape == (3, 7)
    assert np.all(np.diff(alphas) < 0)
    a2, c2, _ = enet_path(X, y, l1_ratio=0.5, n_alphas=5)
    assert c2.shape == (3, 5)


def test_lassocv_attributes():
    m = LassoCV(cv=3, n_alphas=10, random_state=0).fit(X, y)
    assert m.alphas_.shape == (10,)
    assert m.mse_path_.shape == (10, 3)
    assert m.alpha_ in m.alphas_


def test_logistic_regression_binary_and_proba():
    m = LogisticRegression().fit(X, yc)
    p = m.predict_proba(X)
    assert p.shape == (40, 2)
    np.testing.assert_allclose(p.sum(axis=1), 1.0)
    assert m.coef_.shape == (1, 3)
    assert m.intercept_.shape == (1,)
    assert m.score(X, yc) > 0.9
    assert m.decision_function(X).shape == (40,)


def test_logistic_regression_multiclass_shapes():
    y3 = np.digitize(X[:, 0], [-0.5, 0.5])
    for mc in ("ovr", "multinomial"):
        m = LogisticRegression(multi_class=mc, solver="lbfgs").fit(X, y3)
        assert m.coef_.shape == (3, 3)
        np.testing.assert_allclose(m.predict_proba(X).sum(axis=1), 1.0)


def test_logistic_regression_C_regularization_effect():
    strong = LogisticRegression(C=1e-4).fit(X, yc)
    weak = LogisticRegression(C=1e4).fit(X, yc)
    assert np.linalg.norm(strong.coef_) < np.linalg.norm(weak.coef_)


def test_logistic_l1_with_liblinear_gives_sparse():
    m = LogisticRegression(penalty="l1", C=0.05, solver="liblinear").fit(X, yc)
    assert np.sum(m.coef_ == 0) >= 1


def test_logistic_invalid_params_raise():
    with pytest.raises(ValueError):
        LogisticRegression(C=-1).fit(X, yc)
    with pytest.raises(ValueError):
        LogisticRegression(penalty="l1", solver="lbfgs").fit(X, yc)
    with pytest.raises(ValueError):
        LogisticRegression().fit(X, np.zeros(40))


def test_logistic_class_weight_balanced_runs():
    m = LogisticRegression(class_weight="balanced").fit(X, yc)
    assert m.classes_.tolist() == [0, 1]


def test_logistic_cv_attributes():
    m = LogisticRegressionCV(Cs=3, cv=3).fit(X, yc)
    assert m.Cs_.shape == (3,)
    assert m.C_.shape == (1,)


def test_sgd_classifier_and_partial_fit():
    m = SGDClassifier(max_iter=50, tol=None, random_state=0).fit(X, yc)
    assert m.coef_.shape == (1, 3)
    assert m.score(X, yc) > 0.8
    p = SGDClassifier(random_state=0)
    p.partial_fit(X, yc, classes=[0, 1])
    assert p.t_ > 1
    with pytest.raises(ValueError):
        SGDClassifier().partial_fit(X, yc)  # classes required first call


def test_sgd_classifier_proba_needs_log_loss():
    m = SGDClassifier(loss="hinge", max_iter=5, tol=None).fit(X, yc)
    with pytest.raises(AttributeError):
        m.predict_proba(X)
    m = SGDClassifier(loss="log", max_iter=5, tol=None).fit(X, yc)
    assert m.predict_proba(X).shape == (40, 2)


def test_sgd_regressor_fits_linear_data():
    m = SGDRegressor(max_iter=2000, tol=None, random_state=0,
                     penalty=None, eta0=0.01).fit(X, y)
    np.testing.assert_allclose(m.coef_, COEF, atol=0.1)


def test_perceptron_and_passive_aggressive():
    for est in (Perceptron(max_iter=50, tol=None, random_state=0),
                PassiveAggressiveClassifier(max_iter=50, tol=None,
                                            random_state=0)):
        est.fit(X, yc)
        assert est.score(X, yc) > 0.8


def test_omp_selects_requested_nonzeros():
    m = OrthogonalMatchingPursuit(n_nonzero_coefs=2).fit(X, y)
    assert np.count_nonzero(m.coef_) == 2
    coef = orthogonal_mp(X, y - 3.0, n_nonzero_coefs=3)
    np.testing.assert_allclose(coef, COEF, atol=1e-8)


def test_bayesian_ridge_and_ard():
    b = BayesianRidge().fit(X, y)
    np.testing.assert_allclose(b.coef_, COEF, atol=1e-2)
    assert b.alpha_ > 0 and b.lambda_ > 0
    pred, std = b.predict(X[:3], return_std=True)
    assert pred.shape == std.shape == (3,)
    a = ARDRegression().fit(X, y)
    np.testing.assert_allclose(a.coef_, COEF, atol=0.15)


def test_huber_robust_to_outliers():
    yo = y.copy()
    yo[:3] += 100
    h = HuberRegressor().fit(X, yo)
    o = LinearRegression().fit(X, yo)
    assert np.abs(h.coef_ - COEF).max() < np.abs(o.coef_ - COEF).max()
    assert h.outliers_[:3].all()


def test_ransac_and_theilsen():
    yo = y.copy()
    yo[:4] += 50
    r = RANSACRegressor(random_state=0).fit(X, yo)
    assert r.inlier_mask_.shape == (40,)
    assert not r.inlier_mask_[:4].any()
    t = TheilSenRegressor(random_state=0).fit(X, y)
    np.testing.assert_allclose(t.coef_, COEF, atol=1e-6)


def test_lars_and_lasso_lars_path():
    alphas, active, coefs = lars_path(X, y, method="lasso")
    assert coefs.shape[0] == 3
    assert coefs.shape[1] == len(alphas)
    assert alphas[0] >= alphas[-1]
    assert sorted(active) == [0, 1, 2]
    m = Lars(n_nonzero_coefs=2).fit(X, y)
    assert np.count_nonzero(m.coef_) == 2
    ll = LassoLars(alpha=100.).fit(X, y)
    assert np.all(ll.coef_ == 0)


def test_get_set_params_and_sparsify():
    m = Ridge(alpha=2.0)
    assert m.get_params()["alpha"] == 2.0
    m.set_params(alpha=5.0)
    assert m.alpha == 5.0
    with pytest.raises(ValueError):
        m.set_params(bogus=1)
    assert sp.issparse(Lasso(alpha=0.1).fit(X, y).sparse_coef_)
    l = LogisticRegression().fit(X, yc).sparsify()
    assert sp.issparse(l.coef_)
    assert l.predict(X).shape == (40,)
    l.densify()
    assert isinstance(l.coef_, np.ndarray)
