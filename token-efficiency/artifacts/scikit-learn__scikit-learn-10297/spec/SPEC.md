# Specification: `sklearn/linear_model/` (scikit-learn 0.19-dev, Python 3.6 era)

Generalised linear models: least squares, ridge, lasso/elastic-net, LARS, OMP, Bayesian, robust, logistic and SGD-based linear models. Code uses `externals.six`, `externals.joblib`, and the legacy `cross_validation`/`model_selection` APIs side by side.

## Modules (all under `sklearn/linear_model/`)

| File | Purpose / main public names |
|---|---|
| `__init__.py` | Re-exports the public API and defines `__all__` (also exports SGD loss classes `Hinge`, `Log`, `ModifiedHuber`, `SquaredLoss`, `Huber`). New public estimators must be added here. |
| `base.py` | Shared infrastructure: `LinearModel` (abstract; `predict`, `_decision_function = X·coef_ + intercept_`, `_set_intercept`), `LinearClassifierMixin` (`decision_function`, `predict`, `_predict_proba_lr`), `SparseCoefMixin` (`densify`, `sparsify`), `LinearRegression`, `_preprocess_data` (centering/normalising; replaces deprecated `center_data`, `sparse_center_data`), `_rescale_data` (sample weights via sqrt scaling), `make_dataset` (Array/CSR dataset for Cython), `_pre_fit`. |
| `ridge.py` | `ridge_regression` (function; solvers `auto, svd, cholesky, lsqr, sparse_cg, sag`), `Ridge`, `RidgeClassifier`, `RidgeCV`, `RidgeClassifierCV` (efficient leave-one-out via `_RidgeGCV`), private `_solve_*` helpers, `_BaseRidge`, `_BaseRidgeCV`. |
| `logistic.py` | `logistic_regression_path` (coefficients over a grid of `Cs`), `LogisticRegression`, `LogisticRegressionCV`, `_log_reg_scoring_path`, loss/grad/hess helpers (`_logistic_loss_and_grad`, `_multinomial_loss_grad`, …), `_check_solver_option`. Solvers: `liblinear, lbfgs, newton-cg, sag`. |
| `sag.py` + `sag_fast.pyx` | `sag_solver` (stochastic average gradient; used by Ridge and LogisticRegression), `get_auto_step_size`. |
| `coordinate_descent.py` + `cd_fast.pyx` | `lasso_path`, `enet_path`, `_alpha_grid`; `ElasticNet`, `Lasso`, `LinearModelCV` (base), `ElasticNetCV`, `LassoCV`, `MultiTaskElasticNet`, `MultiTaskLasso`, `MultiTaskElasticNetCV`, `MultiTaskLassoCV`; `_path_residuals` is the per-fold worker. |
| `least_angle.py` | `lars_path`, `Lars`, `LassoLars`, `LarsCV`, `LassoLarsCV`, `LassoLarsIC` (AIC/BIC), `_lars_path_residues`. |
| `omp.py` | `orthogonal_mp`, `orthogonal_mp_gram`, `OrthogonalMatchingPursuit`, `OrthogonalMatchingPursuitCV`, `_omp_path_residues`. |
| `bayes.py` | `BayesianRidge`, `ARDRegression`. |
| `huber.py` | `HuberRegressor` (L-BFGS-B on `_huber_loss_and_gradient`; scale `sigma` fitted jointly). |
| `ransac.py` | `RANSACRegressor` (meta-estimator wrapping any regressor; `_dynamic_max_trials`). Attributes `estimator_`, `inlier_mask_`, `n_trials_`. |
| `theil_sen.py` | `TheilSenRegressor` (spatial median of subsample least-squares fits; `_spatial_median`, `_lstsq`, `_breakdown_point`). |
| `stochastic_gradient.py` + `sgd_fast.pyx/.pxd` | `BaseSGD`, `BaseSGDClassifier`, `SGDClassifier`, `BaseSGDRegressor`, `SGDRegressor`, `fit_binary`. Loss/penalty/learning-rate implemented in Cython `sgd_fast`. OvA multiclass via joblib over classes. |
| `passive_aggressive.py`, `perceptron.py` | `PassiveAggressiveClassifier/Regressor`, `Perceptron`: thin subclasses of the SGD base classes with fixed loss/learning-rate settings. |
| `randomized_l1.py` | `RandomizedLasso`, `RandomizedLogisticRegression`, `lasso_stability_path`, `BaseRandomizedLinearModel`: all **deprecated in 0.19** (emit `DeprecationWarning` via `@deprecated`). |
| `setup.py` | Builds Cython extensions `cd_fast`, `sgd_fast`, `sag_fast` (need compiling; `.so` files are in-tree). |

## How the pieces fit

- Nearly every estimator derives from `LinearModel` (base.py) plus `RegressorMixin`/`LinearClassifierMixin`; fitted state is `coef_`, `intercept_`. Prediction is `X @ coef_.T + intercept_`.
- Preprocessing: `fit_intercept`/`normalize`/`copy_X` handled by `_preprocess_data` before solving, then `_set_intercept` restores the intercept. Sample weights are applied by `_rescale_data` where the solver lacks native support.
- CV estimators (`LinearModelCV`, `LarsCV`, `OrthogonalMatchingPursuitCV`, `LogisticRegressionCV`) run per-fold path functions (`_path_residuals`, `_lars_path_residues`, `_omp_path_residues`, `_log_reg_scoring_path`) in `Parallel`, using `model_selection` splitters / `check_cv`, then refit on all data with the best parameter (`alpha_`, `l1_ratio_`, `C_`).
- `LogisticRegression.fit` uses `logistic_regression_path` for each class (OvR) or once (multinomial); liblinear goes through `svm.base._fit_liblinear`. Ridge `sag` and LogisticRegression `sag` call `sag_solver`. Lasso/ElasticNet call `cd_fast` via `enet_path`.
- SGD: `PassiveAggressive*` and `Perceptron` reuse `BaseSGDClassifier/Regressor` (`partial_fit`, `fit`, `warm_start`).

## External callers

- `sklearn/decomposition/dict_learning.py`: `Lasso`, `LassoLars`, `Lars`, `orthogonal_mp_gram`; `decomposition/sparse_pca.py`: `ridge_regression`.
- `sklearn/covariance/graph_lasso_.py`: `lars_path`, `cd_fast`.
- `sklearn/discriminant_analysis.py`, `sklearn/svm/classes.py`: `LinearClassifierMixin`, `SparseCoefMixin` (svm also reuses them for `LinearSVC`).
- `sklearn/kernel_ridge.py`: `ridge._solve_cholesky_kernel`.
- `sklearn/preprocessing/_target.py`: default `LinearRegression`.
- `sklearn/utils/estimator_checks.py`: imports `BaseSGD`. Common tests in `sklearn/tests/test_common.py` iterate over all estimators here, so changes must satisfy the estimator API checks (`get_params`/`set_params`, `__init__` only stores params, no validation there).

## Behaviour callers rely on

- Params are validated in `fit`, not `__init__`. Bad values raise `ValueError` (e.g. LogisticRegression: `C<0`, `max_iter<=0`, `tol<0`, bad `solver`/`multi_class`/`penalty`; unsupported combos such as `newton-cg/lbfgs/sag` with `l1`, `liblinear` with `multinomial`; fewer than 2 classes). `predict`/`decision_function` before `fit` raises `NotFittedError`.
- Defaults: `fit_intercept=True`, `normalize=False`, `copy_X=True`. Ridge `alpha=1.0, solver='auto', tol=1e-3`. Lasso/ElasticNet `alpha=1.0`, ElasticNet `l1_ratio=0.5`, `max_iter=1000`, `tol=1e-4`, `selection='cyclic'`, `positive=False`. LogisticRegression `penalty='l2', C=1.0, solver='liblinear', max_iter=100, multi_class='ovr', tol=1e-4`; LogisticRegressionCV `solver='lbfgs', Cs=10`. SGD `loss='hinge'` (classifier) / `'squared_loss'` (regressor), `penalty='l2', alpha=1e-4, l1_ratio=0.15`; `max_iter`/`tol` default `None` and `n_iter` is deprecated (if `n_iter` is set, it overrides with a warning; otherwise legacy default 5 iterations with a `FutureWarning`).
- Output shapes: `coef_` is `(n_features,)` for single target, `(n_targets, n_features)` for multi-target; binary classifiers have `coef_` shape `(1, n_features)` and `intercept_` `(1,)`; `intercept_` is scalar `0.0` when `fit_intercept=False` for single-target regressors.
- Sparse input: supported by Ridge, Lasso/ElasticNet, LogisticRegression, SGD, etc.; `LinearRegression` and Ridge handle sparse via `lsqr`/`sparse_cg`/`sag` without densifying. Where unsupported (LARS, OMP, Huber with sparse), `check_array` raises `TypeError`/`ValueError`.
- `predict_proba` on LogisticRegression is OvR-normalised for `multi_class='ovr'`, softmax for `multinomial`; SGD `predict_proba` only for `log`/`modified_huber`, otherwise `AttributeError`.
- Multi-output: `lasso_path`/`enet_path` accept 2-D `y` (multi-task) and return `(alphas, coefs, dual_gaps)`; the `*CV` classes for single-target (`LassoCV`, `ElasticNetCV`) raise `ValueError` if `y.ndim != 1`, so use the `MultiTask*CV` classes.
- `warm_start=True` reuses previous `coef_`/`intercept_` (ElasticNet, Logistic, SGD, Huber).
- `random_state` governs `sag`, SGD shuffling, `selection='random'`, RANSAC, TheilSen; results are deterministic given a seed.
- Cython modules (`cd_fast`, `sgd_fast`, `sag_fast`) must be rebuilt after editing `.pyx` (`python setup.py build_ext -i`).

## Tests

Tests live in `sklearn/linear_model/tests/` (one `test_<module>.py` per module, plus `test_sparse_coordinate_descent.py`). Run:

```
./t python -m pytest sklearn/linear_model -q
./t python -m pytest sklearn/linear_model/tests/test_logistic.py -q   # single file
# There is no test_ridge.py in this tree; ridge is covered via test_sag.py, test_base.py and sklearn/tests/test_common.py.
./t python -m pytest sklearn/tests/test_common.py -q -k "Ridge or Lasso or Logistic or SGD"
```

Check-listed external users worth re-running after changes: `sklearn/decomposition/tests`, `sklearn/covariance/tests`, `sklearn/svm/tests`, `sklearn/tests/test_kernel_ridge.py`, `sklearn/tests/test_discriminant_analysis.py`.
