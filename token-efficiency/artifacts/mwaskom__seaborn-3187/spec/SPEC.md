# SPEC: `seaborn/` and `seaborn/_core/` (version 0.12.2.dev0)

Two generations of code live side by side:

- **Classic API** (`seaborn/*.py`): function-based plots (`scatterplot`, `histplot`, `catplot`, `heatmap`, ...) and grid classes, built on `_oldcore.py`.
- **Objects API** (`seaborn/objects.py` + `seaborn/_core/`): declarative `Plot`, with `Mark`s (`seaborn/_marks/`) and `Stat`s (`seaborn/_stats/`), which are outside this spec but are used by it.

## Package top level (`seaborn/`)

`__init__.py` star-imports `rcmod, utils, palettes, relational, regression, categorical, distributions, matrix, miscplot, axisgrid, widgets`, plus `colors.xkcd_rgb`, `colors.crayons` and `cm`. It snapshots `matplotlib.rcParams` into `_orig_rc_params` and sets `__version__`. It does **not** import `objects`; users do `import seaborn.objects as so`.

| Module | Purpose / main contents |
|---|---|
| `objects.py` | Public namespace for the Objects API. Re-exports `Plot`, `Mark` and subclasses (Area, Band, Bar, Bars, Dot, Dots, Dash, Line, Lines, Path, Paths, Range, Text), `Stat` and subclasses (Agg, Est, Count, Hist, KDE, Perc, PolyFit), moves (`Dodge, Jitter, Norm, Shift, Stack, Move`) and scales (`Nominal, Continuous, Temporal, Scale`). No logic. |
| `_oldcore.py` | Engine of the classic API. `VectorPlotter` (variable assignment, long/wide data parsing, semantic mapping, axis setup, iteration over subsets), `SemanticMapping` with `HueMapping`, `SizeMapping`, `StyleMapping`. Also `VariableType`/`variable_type`, `infer_orient`, `categorical_order`, `unique_dashes`, `unique_markers`. These helpers are duplicated in `_core/rules.py` for the Objects API. |
| `relational.py` | `relplot`, `scatterplot`, `lineplot`, with `_RelationalPlotter`. |
| `distributions.py` | `histplot`, `kdeplot`, `ecdfplot`, `rugplot`, `displot`, `distplot` (deprecated), with `_DistributionPlotter`. Uses `_statistics`. |
| `categorical.py` | `catplot`, strip/swarm/box/violin/boxen/point/bar/count plots, with `_CategoricalPlotter`. Uses `algorithms.bootstrap` and `_statistics.EstimateAggregator`. |
| `regression.py` | `lmplot`, `regplot`, `residplot`, with `_LinearPlotter`/`_RegressionPlotter`. Uses `algorithms.bootstrap`. |
| `matrix.py` | `heatmap`, `clustermap`, `ClusterGrid`, `_HeatMapper`, `_DendrogramPlotter`. |
| `axisgrid.py` | `FacetGrid`, `PairGrid`, `JointGrid`, `Grid`, plus `pairplot`, `jointplot`. Imports from `_oldcore`. |
| `_statistics.py` | Stats helpers for the classic API. `KDE`, `Histogram`, `ECDF`, `EstimateAggregator` (estimator plus errorbar spec: `ci`, `pi`, `se`, `sd`, or a callable). |
| `algorithms.py` | `bootstrap(*args, n_boot, func, units, seed)` returns an array of resampled statistics. `_handle_random_seed` accepts an int, a `Generator`/`RandomState`, or None. |
| `palettes.py` | `color_palette`, `husl_palette`, `hls_palette`, `cubehelix_palette`, `light_palette`, `dark_palette`, `diverging_palette`, `blend_palette`, `mpl_palette`, `set_color_codes`, and the `_ColorPalette` list subclass. `color_palette` is used by both APIs. |
| `rcmod.py` | `set_theme`/`set`, `set_style`, `set_context`, `axes_style`, `plotting_context`, `set_palette`, `reset_defaults`, `reset_orig`. `axes_style` and `plotting_context` return dict-like context managers. `Plot.theme` uses `axes_style`/`plotting_context`. |
| `utils.py` | Helpers: `despine`, `desaturate`, `saturate`, `set_hls_values`, `load_dataset`/`get_dataset_names` (needs network or cache), `axis_ticklabels_overlap`, `locator_to_legend_entries`, `relative_luminance`, `to_utf8`, `move_legend`, `ci`, `ci_to_errsize`, `remove_na`, `get_color_cycle`, `_check_argument`, `_assign_default_kwargs`, `_deprecate_positional_args`, etc. |
| `widgets.py` | Notebook widgets: the `choose_*_palette` functions. |
| `miscplot.py` | `palplot`, `dogplot`. |
| `cm.py` | Registers the rocket/mako/vlag/icefire colormaps (and `_r` versions) with matplotlib at import. |
| `_compat.py` | Matplotlib-version shims: `MarkerStyle`, `norm_from_scale`, `scale_factory`, `set_scale_obj`, `get_colormap`, `register_colormap`, `set_layout_engine`, `share_axis`. |
| `_decorators.py` | `share_init_params_with_map(cls)` makes `cls.map` a classmethod with `__init__`'s signature. |
| `_docstrings.py` | `DocstringComponents` (shared docstring fragments, `from_nested_components`), and the `_core_docs` dict. |
| `_testing.py` | Assertion helpers used by tests: `assert_artists_equal`, `assert_legends_equal`, `assert_plots_equal`, `assert_colors_equal`. |

Classic plotting functions are public entry points. `_oldcore`, `_statistics`, `algorithms`, `utils` and `palettes` are shared internally. Nothing in the classic modules imports `_core`, except through `objects`.

## Objects API core (`seaborn/_core/`)

`__init__.py` is empty. Callers use `seaborn.objects` or import the submodules directly. `_marks` imports `_core.scales`, `_core.properties` and `_core.typing`. `_stats` imports `_core.groupby`, `_core.scales` and `_core.rules`. `_core/moves.py` is exported directly through `objects`.

### `plot.py`
- `Plot(*args, data=None, **variables)`: an immutable-style builder. Every method (`add`, `pair`, `facet`, `scale`, `share`, `limit`, `label`, `layout`, `theme`, `on`) clones the plot and returns the new one. The signature is built dynamically by `build_plot_signature`. Layers, facet/pair specs and scales are held in `Layer`, `FacetSpec` and `PairSpec` TypedDicts.
- `Plot.plot(pyplot=False)` compiles the spec into a `Plotter` and returns it. `Plot.show()` and `Plot.save()` call `plot` and then forward to the `Plotter`. Plots also render through `_repr_png_`, in notebooks.
- `Plotter` owns the matplotlib figure, the `Subplots` and the compiled scales, and runs the pipeline. It does this in order: set up the figure, then `_transform_coords`, `_compute_stats`, `_setup_scales`, `_plot_layer`, `_make_legend`, `_finalize_figure`.
- `theme_context(params)` temporarily applies rcParams.
- Positional args are `(data, x, y)` (see `_resolve_positionals`). Passing the same thing by name and by position raises `TypeError`.
- Raises:
  - `TypeError` for unknown property names in `Plot()`; for a non-`Mark` first arg to `add`; for `Plot + x` (the "isn't ggplot" message); for a wrong `on` target type; and for `theme()` with other than one positional arg.
  - `RuntimeError` for a list `facet(order=...)` when faceting on both col and row, and for sharing paired categorical axes on matplotlib<3.4.
  - `ValueError` when `pair(cross=False)` is given x and y lists of unequal length.
- `Plot.on(target)` accepts an `Axes`, `SubFigure` or `Figure`. `plot(pyplot=False)` does not register the figure with pyplot.

### `data.py`
`PlotData(data, variables)` parses variable specs into a `frame`, a `names` dict (plot variable to source name, used for axis labels) and an `ids` dict. A spec can be a column or index-level name, a vector or None. `join(data, variables)` returns a new `PlotData` for layers. Passing `data=None` inherits the source data. A variable set to None is dropped. Variables that are new replace inherited ones.

### `rules.py`
- `variable_type(vector, boolean_type="numeric")` returns a `VarType` equal to `"numeric"`, `"categorical"` or `"datetime"`. Empty or all-NA data counts as numeric. Strings and mixed data are categorical.
- `categorical_order(vector, order=None)` returns `order` if given. Otherwise it uses the `category` dtype's categories, or the values in order of appearance (sorted if numeric), with nulls dropped.
- `VarType` validates its value.

### `scales.py`
- `Scale` (a dataclass with `values` and `_priority`) is the base class. `Nominal(values, order)`, `Continuous(values, norm, trans)`, `Temporal` and `ContinuousBase` are the concrete scales. `Ordinal` and `Discrete` are stubs.
- `Continuous.tick(...)` and `.label(...)` configure locators and formatters. `Temporal.tick` and `.label` do the same for dates. `Nominal` has `tick` and `label` too.
- `scale._setup(data, prop, axis)` returns a **copy** that holds the transformation pipeline. `__call__(data)` applies it.
- `trans` can be a string (`"log"`, `"symlog"`, `"logit"`, `"sqrt"`, `"pow"`, optionally with a base or exponent suffix such as `"log2"` or `"pow3"`) or a `(forward, inverse)` tuple.
- `PseudoAxis` stands in for a matplotlib axis when a scale is used for a non-coordinate property.
- Helpers: `_make_*_transforms` return `(forward, inverse)` pairs.

### `properties.py`
`Property` is the base: `default_scale`, `infer_scale`, `get_mapping`, `standardize`. A module-level `PROPERTIES` dict maps names to instances, and it decides which names are accepted as plot variables.
- Coordinate: `Coordinate` (x, y).
- `IntervalProperty`: `PointSize`, `LineWidth`, `EdgeWidth`, `Stroke`, `Alpha`, `Offset`, `FontSize`.
- `ObjectProperty`: `Marker`, `LineStyle`, `TextAlignment` (and its `HorizontalAlignment`/`VerticalAlignment` subclasses).
- Other: `Color`, `Fill`.

Data type picks the default scale: numeric gives `Continuous`, categorical gives `Nominal` and datetime gives `Temporal`. `infer_scale` accepts a Scale instance, a string shorthand (such as `"log"`), or a palette, list or dict (which becomes `Nominal` or `Continuous` values). A `values` dict lacking entries for some levels raises `ValueError`. A list that is too short warns (`UserWarning`) and cycles; one that is too long warns and is truncated. `Color` handles named palettes, colormaps, lists, dicts and `(lo, hi)` tuples, and returns RGBA arrays.

### `groupby.py`
`GroupBy(order)`: `order` is a list of variable names or a dict of name to level order (None means default). An empty `order` raises `ValueError`. Grouping uses the Cartesian product of levels, in level order, for variables present in `data`. `agg(data, ...)` returns one row per combination, with NaN for absent ones, and raises `ValueError` if no grouping variable is in `data`. `apply(data, func, ...)` calls `func` per group, keeps only groups that occur, and re-adds the group ids. With no grouping variable present, it applies `func` to the whole frame. Result columns keep the original order, with new ones appended.

### `moves.py`
`Move` (`__call__(data, groupby, orient, scales)`, `group_by_orient`) and dataclass subclasses `Jitter(width, x, y, seed)`, `Dodge(empty="keep"|"drop"|"fill", gap, by)`, `Stack`, `Shift(x, y)` and `Norm(func="max", where, by, percent)`. They return a new DataFrame.

### `subplots.py`
`Subplots(subplot_spec, facet_spec, pair_spec)` works out grid dimensions, wrapping and axis sharing. `init_figure(pair_spec, pyplot=False, figure_kws=None, target=None)` returns the figure and fills `self._subplot_list` (axes plus position and facet/pair values). It raises `RuntimeError` when pairing and faceting use the same dimension, when `wrap` is combined with both `col` and `row`, or when `target` is an `Axes` while faceting/pairing needs several.

### `typing.py`
Type aliases (`VariableSpec`, `DataSource`, `OrderSpec`, `ColorSpec`, `DashPattern`, `MarkerPattern`, ...) and the `Default` sentinel (`default`).

## Invariants
- `Plot` methods never mutate the plot they are called on; `Scale._setup` copies.
- `categorical_order` output never contains nulls.
- `Plot` variable names must be in `PROPERTIES`; paired variables use internal names `x0`, `y1`, ....

## Running the tests
Use `./t` to enter the project environment:

```
./t python -m pytest tests/_core tests/_marks tests/_stats        # Objects API
./t python -m pytest tests/test_core.py tests/test_statistics.py tests/test_algorithms.py   # _oldcore etc.
./t bash -c 'python -m pytest tests -n auto 2>&1 | tail -30'      # everything (needs pytest-xdist)
```

The `tests/_core/` directory has one file per module (`test_data`, `test_groupby`, `test_moves`, `test_properties`, `test_rules`, `test_scales`, `test_subplots`; there is no `test_plot.py` in this checkout). Classic modules map to `tests/test_<module>.py`. `tests/conftest.py` closes all figures and seeds numpy after each test, and provides data fixtures. Lint is `flake8 seaborn`, and type checking is `mypy --follow-imports=skip seaborn/_core seaborn/_marks seaborn/_stats`. The `Makefile` has these targets.
