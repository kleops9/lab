# Spec: `sklearn/` (top-level modules) and `sklearn/feature_selection/`

Version `1.3.dev0`. Other sub-packages (linear_model, ensemble, utils, ...) are out of scope.

## 1. `sklearn/` top level

| File | Purpose / main objects |
|---|---|
| `__init__.py` | `__version__`; `__all__` lists sub-modules (incl. `feature_selection`) plus `clone`, `get_config`, `set_config`, `config_context`, `show_versions`. |
| `_config.py` | Global and thread-local config. `get_config()` returns a copy; `set_config(...)` mutates the thread-local copy; `config_context(...)` restores on exit. Keys: `assume_finite`, `working_memory`, `print_changed_only`, `display`, `pairwise_dist_chunk_size`, `enable_cython_pairwise_dist`, `array_api_dispatch`, `transform_output`. |
| `base.py` | `clone`, `BaseEstimator` (`get_params`/`set_params`, `_validate_data`, `_validate_params`, `_get_tags`/`_more_tags`), mixins (`ClassifierMixin`, `RegressorMixin`, `ClusterMixin`, `TransformerMixin` (adds `fit_transform`, `set_output`), `MetaEstimatorMixin`, `OneToOneFeatureMixin`, ...), `is_classifier`/`is_regressor`/`is_outlier_detector`. |
| `exceptions.py` | `NotFittedError` (a `ValueError` and `AttributeError`), `ConvergenceWarning`, `DataConversionWarning`, `FitFailedWarning`, `UndefinedMetricWarning`, etc. |
| `pipeline.py` | `Pipeline`, `make_pipeline`, `FeatureUnion`, `make_union`. Selectors are commonly pipeline steps. |
| `calibration.py` | `CalibratedClassifierCV`, `CalibrationDisplay`, `calibration_curve`. |
| `dummy.py` | `DummyClassifier`, `DummyRegressor`. |
| `discriminant_analysis.py` | `LinearDiscriminantAnalysis`, `QuadraticDiscriminantAnalysis`. |
| `isotonic.py` (+ `_isotonic.pyx`) | `IsotonicRegression`, `isotonic_regression`, `check_increasing`. |
| `kernel_approximation.py` | `RBFSampler`, `Nystroem`, `SkewedChi2Sampler`, `AdditiveChi2Sampler`, `PolynomialCountSketch`. |
| `kernel_ridge.py` | `KernelRidge`. |
| `multiclass.py` | `OneVsRestClassifier`, `OneVsOneClassifier`, `OutputCodeClassifier`. |
| `multioutput.py` | `MultiOutputRegressor`, `MultiOutputClassifier`, `ClassifierChain`, `RegressorChain`. |
| `naive_bayes.py` | `GaussianNB`, `MultinomialNB`, `ComplementNB`, `BernoulliNB`, `CategoricalNB`. |
| `random_projection.py` | `GaussianRandomProjection`, `SparseRandomProjection`, `johnson_lindenstrauss_min_dim`. |
| `_min_dependencies.py`, `_distributor_init.py`, `conftest.py` | Min dependency versions; distribution hook; pytest config (`global_dtype`, `pyplot` fixtures, collection/skip rules). |

Convention for estimators: `__init__` only stores parameters; `fit` calls `self._validate_params()` (from `_parameter_constraints`), returns `self`, and sets trailing-underscore attributes. Tests: `sklearn/tests/` (`test_pipeline.py`, `test_common.py`, `test_metaestimators.py`, `test_base.py`, ...).

## 2. `sklearn/feature_selection/`

`__init__.py` re-exports: `SelectorMixin`, `VarianceThreshold`, `SelectKBest`, `SelectPercentile`, `SelectFpr`, `SelectFdr`, `SelectFwe`, `GenericUnivariateSelect`, `RFE`, `RFECV`, `SelectFromModel`, `SequentialFeatureSelector`, and `chi2`, `f_classif`, `f_oneway`, `f_regression`, `r_regression`, `mutual_info_classif`, `mutual_info_regression`.

### `_base.py`
- `SelectorMixin(TransformerMixin)`: subclasses implement abstract `_get_support_mask()` (boolean, length `n_features_in_`). Provides:
  - `get_support(indices=False)`: mask, or integer indices.
  - `transform(X)`: validates (`dtype=None`, `accept_sparse="csr"`, `reset=False`; NaN/inf rejected unless the `allow_nan` tag), then `_transform`.
  - `_transform`: nothing selected gives a `UserWarning` and an `(n_samples, 0)` array. Mask/`X` width mismatch raises `ValueError`. Otherwise `X[:, safe_mask(X, mask)]` (sparse stays sparse).
  - `inverse_transform(X)`: re-inserts zero columns (dense and sparse). Wrong width raises `ValueError`.
  - `get_feature_names_out(input_features=None)`: input names (default `x0..`) masked by support.
- `_get_feature_importances(estimator, getter, transform_func=None, norm_order=1)`, used by RFE and SelectFromModel:
  - `"auto"` uses `coef_` (`_coef_` for PLS), else `feature_importances_`, else `ValueError`. Other strings go through `attrgetter` (dotted paths work); callables get the estimator.
  - `"norm"`: abs for 1-D, else `norm_order` norm over axis 0. `"square"`: squares, summed over axis 0 if 2-D. Other values raise `ValueError`.

### `_univariate_selection.py`
- Score functions return `(scores, pvalues)`, except `r_regression` (correlations only): `f_classif`, `f_oneway(*args)`, `chi2` (negative `X` raises `ValueError`), `f_regression(X, y, *, center=True, force_finite=True)`, `r_regression(X, y, *, center=True, force_finite=True)`.
- `_BaseFilter(SelectorMixin, BaseEstimator)`: `fit(X, y)` validates (`csr`/`csc`, `multi_output=True`), runs `_check_params`, calls `score_func(X, y)`. A list/tuple result sets `scores_` and `pvalues_`; a bare array sets `pvalues_ = None`. Tag `requires_y=True`.
- Selectors (all `score_func=f_classif` by default):
  - `SelectPercentile(percentile=10)`: 0 selects none, 100 all. Ties are kept in feature order, capped at `int(n*percentile/100)`.
  - `SelectKBest(k=10)`: `"all"` selects all, 0 none. `k > n_features` raises `ValueError` at fit. Stable mergesort, so ties go to the earlier index.
  - `SelectFpr(alpha=5e-2)`: `pvalues_ < alpha`.
  - `SelectFdr(alpha=5e-2)`: Benjamini-Hochberg.
  - `SelectFwe(alpha=5e-2)`: `pvalues_ < alpha / n_features`.
  - `GenericUnivariateSelect(mode="percentile", param=1e-5)`: `mode` in `percentile|k_best|fpr|fdr|fwe`; builds the matching selector via `_make_selector` and delegates. Set `param` explicitly, since 1e-5 suits only some modes.
- `_clean_nans` maps NaN scores to the dtype minimum so they are never preferred. Fpr/Fdr/Fwe need p-values, so a score-only `score_func` breaks them.

### `_variance_threshold.py`
- `VarianceThreshold(threshold=0.0)`: `fit` accepts sparse and NaN (ignored) input, computes float64 `variances_`. When `threshold == 0` it takes min(variance, peak-to-peak) to catch constant features despite rounding. Raises `ValueError` if no feature exceeds the threshold (extra note for one-sample `X`). Support is `variances_ > threshold`. Tag `allow_nan=True`.

### `_from_model.py`
- `SelectFromModel(estimator, *, threshold=None, prefit=False, norm_order=1, max_features=None, importance_getter="auto")`:
  - `fit(X, y=None, **fit_params)`: clones and fits into `estimator_`. With `prefit=True` it deep-copies the fitted estimator; an unfitted one raises `NotFittedError`.
  - `partial_fit` is exposed only if the estimator has it.
  - `max_features` is an int or callable of `X`. `_check_max_features` validates it to `0..n_features` and stores `max_features_`.
  - `n_features_in_` delegates to `estimator_`; `feature_names_in_` is copied from it if present.
  - `threshold_` property. Support is importance (norm-aggregated) `>= threshold`, limited to the top `max_features` (stable sort, so ties go to the lower index).
  - With `prefit=True` and a callable `max_features`, `transform` without `fit` raises `NotFittedError`.
- `_calculate_threshold`: `None` becomes `1e-5` for L1-penalised estimators (`penalty == "l1"`, "Lasso" in the class name, ElasticNet with `l1_ratio` 1), else `"mean"`. Accepts `"mean"`, `"median"`, scaled forms like `"1.25*mean"`, or numbers. Other strings raise `ValueError`.

### `_rfe.py`
- `RFE(estimator, *, n_features_to_select=None, step=1, verbose=0, importance_getter="auto")`:
  - `n_features_to_select`: `None` is half, a float in (0, 1] is a fraction, an int is a count.
  - `step`: int, or float in (0, 1) as a fraction of the original feature count (minimum 1).
  - Each round refits a clone on the remaining features and drops the lowest *squared* importances.
  - Needs at least 2 features. Sparse input is accepted as csc. `fit(X, y, **fit_params)` forwards `fit_params`.
  - Sets `estimator_`, `n_features_`, `support_`, `ranking_` (1 means selected), and `classes_` (property). `predict`, `score`, `decision_function`, `predict_proba`, `predict_log_proba` transform `X` then delegate to `estimator_`.
  - `_fit(..., step_score=...)` is internal, used by RFECV to fill `scores_`.
- `RFECV(estimator, *, step=1, min_features_to_select=1, cv=None, scoring=None, verbose=0, n_jobs=None, importance_getter="auto")`:
  - `fit(X, y, groups=None)` runs an RFE per CV split (`_rfe_single_fit`, via `Parallel` if `n_jobs != 1`).
  - It sums scores across folds, picks the best count (fewest features on ties, never below `min_features_to_select`), then refits RFE on all of `X`.
  - Adds `cv_results_` (`mean_test_score`, `std_test_score`, `split{i}_test_score`, ordered fewest features first). No `n_features_to_select` parameter. `check_cv` uses stratified CV for classifiers.

### `_sequential.py`
- `SequentialFeatureSelector(estimator, *, n_features_to_select="warn", tol=None, direction="forward", scoring=None, cv=5, n_jobs=None)`:
  - Greedy search: each step scores every candidate with `cross_val_score(...).mean()` and takes the best (first index on ties). `"backward"` removes features starting from the full set.
  - `n_features_to_select`:
    - an int in [1, n_features-1] (otherwise `ValueError`);
    - a float, giving `int(n*frac)`;
    - `"auto"`: half of the features if `tol` is None, else stop when the gain is below `tol`;
    - `"warn"` (default) or `None`: `FutureWarning` and half of the features. Setting `tol` then raises `ValueError`.
  - Needs at least 2 features. Sets `support_` and `n_features_to_select_` (the final count). The `allow_nan` tag follows the wrapped estimator.

### `_mutual_info.py`
- `mutual_info_regression` and `mutual_info_classif(X, y, *, discrete_features="auto", n_neighbors=3, copy=True, random_state=None)` return a non-negative `(n_features,)` array of k-NN based MI estimates (via `_estimate_mi`, `_compute_mi_cc`, `_compute_mi_cd`).
- `"auto"` treats sparse `X` as discrete. Continuous columns get small seeded noise, so results depend on `random_state`. They return scores only, so they cannot drive Fpr/Fdr/Fwe.

## 3. Relationships

- **Inside:** all selectors inherit `SelectorMixin`. `RFE`, `SelectFromModel` and `SequentialFeatureSelector` clone a user estimator. `RFECV` builds `RFE` objects. `_BaseFilter` subclasses use `score_func`s from `_univariate_selection` or `_mutual_info`.
- **Depends on:**
  - `base`: `clone`, `BaseEstimator`, mixins.
  - `utils.validation`: `check_is_fitted`, `check_array`.
  - `utils._param_validation`: `Interval`, `StrOptions`, `HasMethods`.
  - `utils._tags`: `_safe_tags`.
  - `model_selection`: `check_cv`, `cross_val_score`.
  - `metrics`: `check_scoring`, `get_scorer_names`.
  - `cross_decomposition._pls._PLS`: special-cased in `_get_feature_importances`.
- **Used by:** `utils/estimator_checks.py` imports `SelectKBest` and `SelectFromModel`. `sklearn/tests` (`test_pipeline`, `test_metaestimators`, `test_base`, `test_common`) and ensemble and utils tests use selectors. Users put them in `Pipeline`.

## 4. Invariants

- Support masks are boolean of length `n_features_in_`. `inverse_transform(transform(X))` zeroes the dropped columns.
- `transform` or `get_support` before `fit` raises `NotFittedError`. A feature-count mismatch raises `ValueError`.
- Parameters are validated at `fit` and raise `InvalidParameterError` (a `ValueError`).
- `set_output` and `get_feature_names_out` work through the mixins.

## 5. Running tests

```
./t python -m pytest sklearn/feature_selection -q
./t python -m pytest sklearn/feature_selection/tests/test_rfe.py -q
./t python -m pytest sklearn/tests/test_pipeline.py sklearn/tests/test_base.py -q
./t python -m pytest sklearn/tests/test_common.py -q -k "SelectKBest or RFE or VarianceThreshold"
```

The feature_selection tests are `test_chi2.py`, `test_from_model.py`, `test_mutual_info.py`, `test_rfe.py`, `test_sequential.py` and `test_variance_threshold.py`. This checkout has no `test_feature_select.py`, so the univariate selectors have little direct coverage. A full run of `sklearn/feature_selection` gave 184 passed and 7 skipped.
