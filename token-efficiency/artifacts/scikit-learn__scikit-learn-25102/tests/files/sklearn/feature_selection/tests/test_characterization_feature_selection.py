"""Characterization tests for sklearn.feature_selection."""
import numpy as np
import pytest
from scipy import sparse

from sklearn.datasets import make_classification, make_regression
from sklearn.exceptions import NotFittedError
from sklearn.feature_selection import (
    RFE,
    RFECV,
    GenericUnivariateSelect,
    SelectFdr,
    SelectFpr,
    SelectFromModel,
    SelectFwe,
    SelectKBest,
    SelectPercentile,
    SequentialFeatureSelector,
    VarianceThreshold,
    chi2,
    f_classif,
    f_oneway,
    f_regression,
    mutual_info_classif,
    mutual_info_regression,
    r_regression,
)
from sklearn.linear_model import Lasso, LinearRegression, LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.tree import DecisionTreeClassifier


@pytest.fixture(scope="module")
def clf_data():
    return make_classification(
        n_samples=100,
        n_features=8,
        n_informative=3,
        n_redundant=0,
        shuffle=False,
        random_state=0,
    )


@pytest.fixture(scope="module")
def reg_data():
    return make_regression(
        n_samples=100,
        n_features=6,
        n_informative=2,
        shuffle=False,
        random_state=0,
        noise=0.1,
    )


# ---- VarianceThreshold ----
def test_variance_threshold_default_removes_constant_columns():
    X = np.array([[0, 2, 0, 3], [0, 1, 4, 3], [0, 1, 1, 3]])
    vt = VarianceThreshold().fit(X)
    assert vt.get_support().tolist() == [False, True, True, False]
    assert vt.transform(X).shape == (3, 2)
    np.testing.assert_allclose(vt.variances_, X.var(axis=0))


def test_variance_threshold_all_removed_raises():
    with pytest.raises(ValueError, match="No feature in X meets the variance"):
        VarianceThreshold(threshold=10).fit(np.array([[1, 2], [1, 3]]))


def test_variance_threshold_negative_threshold_invalid():
    with pytest.raises(ValueError):
        VarianceThreshold(threshold=-1).fit([[1, 2], [3, 4]])


def test_variance_threshold_sparse_input():
    X = sparse.csr_matrix(np.array([[0, 1, 5], [0, 2, 0], [0, 3, 1.0]]))
    out = VarianceThreshold().fit_transform(X)
    assert sparse.issparse(out)
    assert out.shape == (3, 2)


# ---- Univariate scoring functions ----
def test_f_classif_returns_scores_and_pvalues(clf_data):
    X, y = clf_data
    F, p = f_classif(X, y)
    assert F.shape == p.shape == (8,)
    assert np.all((p >= 0) & (p <= 1))


def test_f_regression_and_r_regression_rank_consistently(reg_data):
    X, y = reg_data
    r = r_regression(X, y)
    F, p = f_regression(X, y)
    assert r.shape == F.shape == (6,)
    assert np.all(np.abs(r) <= 1)
    assert np.array_equal(np.argsort(-np.abs(r)), np.argsort(-F))


def test_f_oneway_groups():
    F, p = f_oneway([1, 2, 3, 4], [10, 11, 12, 13])
    assert F > 1 and p < 0.01


def test_chi2_basic_and_negative_input():
    X = np.array([[1, 0], [2, 0], [0, 3], [0, 4]])
    y = np.array([0, 0, 1, 1])
    stat, p = chi2(X, y)
    assert stat.shape == (2,) and np.all(stat > 0)
    with pytest.raises(ValueError, match="Input X must be non-negative"):
        chi2(-X, y)


def test_mutual_info_shapes_and_determinism(clf_data, reg_data):
    X, y = clf_data
    a = mutual_info_classif(X, y, random_state=0)
    b = mutual_info_classif(X, y, random_state=0)
    np.testing.assert_array_equal(a, b)
    assert a.shape == (8,) and np.all(a >= 0)
    Xr, yr = reg_data
    mi = mutual_info_regression(Xr, yr, random_state=0)
    assert mi.shape == (6,)
    assert mi[:2].min() > mi[2:].max()


def test_mutual_info_discrete_features():
    X = np.random.RandomState(0).randint(0, 3, size=(30, 3))
    y = np.random.RandomState(1).randint(0, 2, size=30)
    mi = mutual_info_classif(X, y, discrete_features=True, random_state=0)
    assert mi.shape == (3,)


# ---- Univariate selectors ----
def test_select_kbest_selects_top_k(clf_data):
    X, y = clf_data
    sel = SelectKBest(f_classif, k=3).fit(X, y)
    assert sel.get_support().sum() == 3
    assert sel.transform(X).shape == (100, 3)
    assert sel.scores_.shape == (8,) and sel.pvalues_.shape == (8,)
    top = np.sort(np.argsort(-sel.scores_)[:3])
    assert sel.get_support(indices=True).tolist() == top.tolist()


def test_select_kbest_all_and_too_large_k(clf_data):
    X, y = clf_data
    assert SelectKBest(k="all").fit_transform(X, y).shape == X.shape
    with pytest.raises(ValueError, match="k should be <= n_features = 8"):
        SelectKBest(k=20).fit(X, y)


def test_select_kbest_k_zero_gives_empty():
    X = np.random.RandomState(0).rand(20, 4)
    y = np.arange(20) % 2
    with pytest.warns(UserWarning):
        out = SelectKBest(k=0).fit_transform(X, y)
    assert out.shape == (20, 0)


def test_select_percentile(clf_data):
    X, y = clf_data
    sel = SelectPercentile(f_classif, percentile=50).fit(X, y)
    assert sel.get_support().sum() == 4
    assert SelectPercentile(percentile=100).fit(X, y).get_support().all()


def test_select_fpr_fdr_fwe_transform_matches_support(clf_data):
    X, y = clf_data
    for cls in (SelectFpr, SelectFdr, SelectFwe):
        sel = cls(f_classif, alpha=0.01).fit(X, y)
        assert sel.transform(X).shape[1] == sel.get_support().sum()


def test_generic_univariate_select_modes(clf_data):
    X, y = clf_data
    gus = GenericUnivariateSelect(f_classif, mode="k_best", param=2).fit(X, y)
    assert gus.transform(X).shape == (100, 2)
    gus = GenericUnivariateSelect(f_classif, mode="percentile", param=25)
    assert gus.fit(X, y).transform(X).shape == (100, 2)
    with pytest.raises(ValueError):
        GenericUnivariateSelect(mode="bogus").fit(X, y)


def test_selector_transform_wrong_n_features(clf_data):
    X, y = clf_data
    sel = SelectKBest(k=2).fit(X, y)
    with pytest.raises(ValueError, match="X has 3 features"):
        sel.transform(X[:, :3])


def test_selector_not_fitted():
    with pytest.raises(NotFittedError):
        SelectKBest().transform(np.zeros((2, 2)))


def test_inverse_transform_fills_zeros(clf_data):
    X, y = clf_data
    sel = SelectKBest(k=3).fit(X, y)
    inv = sel.inverse_transform(sel.transform(X))
    assert inv.shape == X.shape
    mask = sel.get_support()
    assert np.all(inv[:, ~mask] == 0)
    np.testing.assert_array_equal(inv[:, mask], X[:, mask])


def test_get_feature_names_out(clf_data):
    X, y = clf_data
    sel = SelectKBest(k=2).fit(X, y)
    idx = sel.get_support(indices=True)
    assert sel.get_feature_names_out().tolist() == [f"x{i}" for i in idx]
    names = list("abcdefgh")
    assert sel.get_feature_names_out(names).tolist() == [names[i] for i in idx]


def test_dataframe_feature_names_and_pandas_output(clf_data):
    pd = pytest.importorskip("pandas")
    X, y = clf_data
    df = pd.DataFrame(X, columns=[f"f{i}" for i in range(8)])
    sel = SelectKBest(k=2).fit(df, y)
    idx = sel.get_support(indices=True)
    expected = [f"f{i}" for i in idx]
    assert sel.get_feature_names_out().tolist() == expected
    sel.set_output(transform="pandas")
    assert list(sel.transform(df).columns) == expected


# ---- SelectFromModel ----
def test_select_from_model_mean_threshold(clf_data):
    X, y = clf_data
    sfm = SelectFromModel(LogisticRegression(max_iter=1000)).fit(X, y)
    assert sfm.threshold_ == pytest.approx(np.mean(np.abs(sfm.estimator_.coef_)))
    assert 0 < sfm.get_support().sum() <= 8


def test_select_from_model_max_features_and_prefit(clf_data):
    X, y = clf_data
    sfm = SelectFromModel(
        DecisionTreeClassifier(random_state=0), max_features=2, threshold=-np.inf
    ).fit(X, y)
    assert sfm.get_support().sum() == 2
    est = DecisionTreeClassifier(random_state=0).fit(X, y)
    pre = SelectFromModel(est, prefit=True, max_features=3, threshold=-np.inf)
    assert pre.transform(X).shape == (100, 3)


def test_select_from_model_lasso_drops_zero_coefs(reg_data):
    X, y = reg_data
    sfm = SelectFromModel(Lasso(alpha=5.0), threshold=1e-5).fit(X, y)
    coef = sfm.estimator_.coef_
    assert sfm.get_support().tolist() == (np.abs(coef) >= 1e-5).tolist()


# ---- RFE / RFECV / Sequential ----
def test_rfe_selects_informative_features(reg_data):
    X, y = reg_data
    rfe = RFE(LinearRegression(), n_features_to_select=2).fit(X, y)
    assert rfe.n_features_ == 2
    assert rfe.get_support().tolist() == [True, True, False, False, False, False]
    assert rfe.ranking_[:2].tolist() == [1, 1]
    assert rfe.ranking_.max() == 5
    assert rfe.predict(X).shape == (100,)


def test_rfe_float_n_features_and_step(reg_data):
    X, y = reg_data
    rfe = RFE(LinearRegression(), n_features_to_select=0.5, step=2).fit(X, y)
    assert rfe.n_features_ == 3


def test_rfe_requires_coef_or_importances(clf_data):
    from sklearn.neighbors import KNeighborsClassifier

    X, y = clf_data
    with pytest.raises(Exception):
        RFE(KNeighborsClassifier()).fit(X, y)


def test_rfecv_attributes(clf_data):
    X, y = clf_data
    rfecv = RFECV(LogisticRegression(max_iter=1000), cv=3).fit(X, y)
    assert 1 <= rfecv.n_features_ <= 8
    assert rfecv.ranking_.shape == (8,)
    assert rfecv.cv_results_["mean_test_score"].shape == (8,)
    assert rfecv.transform(X).shape[1] == rfecv.n_features_


def test_sequential_forward_and_backward(reg_data):
    X, y = reg_data
    fwd = SequentialFeatureSelector(
        LinearRegression(), n_features_to_select=2, cv=3
    ).fit(X, y)
    assert fwd.get_support()[:2].all()
    bwd = SequentialFeatureSelector(
        LinearRegression(), n_features_to_select=2, direction="backward", cv=3
    ).fit(X, y)
    assert bwd.get_support().sum() == 2
    assert fwd.transform(X).shape == (100, 2)


def test_selector_in_pipeline(clf_data):
    X, y = clf_data
    pipe = make_pipeline(SelectKBest(k=3), LogisticRegression(max_iter=1000))
    assert pipe.fit(X, y).score(X, y) == pytest.approx(0.7)
