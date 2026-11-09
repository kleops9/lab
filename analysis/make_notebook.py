"""Builds and runs analysis/analysis.ipynb. Usage (from the repo root):
  TASK_SET=complex .venv/bin/python analysis/collect.py      # results/runs.csv
  .venv/bin/python analysis/make_notebook.py                  # writes and executes the notebook
"""

from pathlib import Path

import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

HERE = Path(__file__).resolve().parent
cells = []
md = lambda s: cells.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: cells.append(nbf.v4.new_code_cell(s.strip()))

md("""
# Characterization tests before changes: main-run analysis

Pre-registered analysis (`prereg/preregistration.md` §5) of the 1,068 main runs, followed by the
exploratory summaries. Confirmatory results are marked **[H1]**, **[H2]**, **[H3]**; everything else is
exploratory. Sensitivity analyses added after the main run are labelled as such.

Data: `results/runs.csv` (one row per run, from `analysis/collect.py`). Model: `analysis/glmm.py`, a
random-intercept logistic regression fitted by maximum likelihood with adaptive Gauss–Hermite
quadrature (tested in `analysis/test_glmm.py`).
""")
code("""
import warnings
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
import matplotlib.pyplot as plt
import stats as S
pd.set_option("display.precision", 3)
df = S.load()
print(len(df), "runs,", df.task.nunique(), "tasks")
df.groupby(["level", "condition"], observed=True).size().unstack()
""")

md("## Outcomes by cell")
code("S.cell_table(df)")
md("""
`regressed tests (mean)` leaves out 7 Django runs whose confirming suite pass crashed (the parallel test
runner died pickling a test error caused by the patch), so tests after the crash went unreported. A test
did error, so their regression outcome stands; only their count is unknown (`suite_incomplete`). One of
them, django-11087 C r1, would otherwise add 6,934 "regressed" tests.
""")
code("df[df.suite_incomplete][['run', 'regression', 'resolved']]")
code("""
reg = S.cluster_bootstrap_rate(df, "regression")
suc = S.cluster_bootstrap_rate(df, "resolved")
fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), sharey=False)
for ax, t, title in ((axes[0], reg, "Regression (broader suite)"), (axes[1], suc, "Task success")):
    t = t.assign(label=t.condition.astype(str) + "\\n" + t.level)
    ax.errorbar(range(len(t)), t.rate, yerr=[t.rate - t.ci_low, t.ci_high - t.rate], fmt="o", capsize=4, color="#3b5b92")
    ax.set_xticks(range(len(t)), t.label)
    ax.set_title(title); ax.set_ylim(0, None); ax.grid(axis="y", alpha=.3)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0%}"))
fig.suptitle("Rate per run, 95% interval from resampling tasks", fontsize=10)
fig.tight_layout(); fig.savefig(S.ROOT / "results" / "fig_rates.png", dpi=150)
""")

md("""
## [H1] Regressions: B against A and A′ at *removed*

`regression ~ condition * coverage + (1 | task)`, A at *removed* as reference. Only A and B were run at
*present*, so the estimable interaction is B × present. Contrasts on the log-odds scale, Wald tests,
Holm correction across the two (α = 0.05).
""")
code("""
fit_reg = S.fit_full(df, "regression")
print(f"task SD on the logit scale: {fit_reg.sigma:.2f}; converged: {fit_reg.converged}")
fit_reg.table()
""")
code("S.h1(fit_reg)")
md("""
The task standard deviation is very large: whether a run regresses depends almost entirely on the task.
Only a few tasks have runs that differ, which is where any condition effect has to show:
""")
code("""
pat = S.task_patterns(df)
print(len(pat), "of", df[df.level == "removed"].task.nunique(), "tasks have a regression in any run at removed;",
      int((pat.min(axis=1) == 3).sum()), "regress in every run of every condition")
pat
""")
md("""
**Sensitivity (added after the main run).** With a task SD this large, Wald standard errors can be
unreliable, so the H1 contrasts are also tested by likelihood ratio, and by a within-task (conditional)
logistic regression that needs no task variance at all.
""")
code("S.lr_tests_h1(df)")
code("""
cl, n_inf = S.conditional_logit(df, "regression")
print(n_inf, "tasks with any within-task variation")
cl
""")

md("""
## [H2] Does B help more when tests are removed?

The B × coverage interaction, estimated on the 36 tasks run at both levels (A and B only).
""")
code("""
fit_h2, h2 = S.h2(df)
print(f"task SD: {fit_h2.sigma:.2f}")
display(fit_h2.table())
h2
""")
code("S.task_patterns(df, level='present')")

md("""
## [H3] Is B's task success non-inferior to A's?

Population-averaged difference in success, B − A, from `resolved ~ condition * coverage + (1 | task)`;
one-sided 95% lower bound (delta method) against a margin of −5 percentage points. The pre-registration
does not name the coverage level; *removed* (all 71 tasks) is the primary reading, *present* is shown too.
""")
code("""
fit_succ = S.fit_full(df, "resolved")
print(f"task SD: {fit_succ.sigma:.2f}")
display(fit_succ.table())
pd.DataFrame([S.h3(fit_succ, level="removed"), S.h3(fit_succ, level="present")]).set_index("level")
""")

md("## Robustness: per-task paired comparison of regression rates (Wilcoxon signed-rank)")
code("pd.DataFrame({'B vs A': S.wilcoxon_regression(df), 'B vs A′': S.wilcoxon_regression(df, a='A′')}).T")

md("""
## Exploratory

### C against B, and A′ against A (within-task logistic regression, *removed*)
Odds ratios against A; `B − A′` row compares B with A′ directly.
""")
code("""
out = {}
for o in ("regression", "resolved"):
    t, n = S.conditional_logit(df, o)
    out[f"{o} ({n} informative tasks)"] = t.odds_ratio.round(3).astype(str) + "  (p=" + t.p.round(3).astype(str) + ")"
pd.DataFrame(out)
""")
code("""
# C − B directly, from the full regression and success models
pd.DataFrame({o: f.contrast({"C": 1, "B": -1}) for o, f in (("regression", fit_reg), ("resolved", fit_succ))}).T
""")

md("""
### Per protocol: only B and C runs that passed the gate
The confirmatory analysis counts every run in its assigned condition. Here B and C runs whose
characterization tests did not pass the gate (after the retry) are left out.
""")
code("""
passed = df.gate_pass_first.astype(bool) | df.gate_pass_after_retry.fillna(False).astype(bool)
pp = df[~df.condition.isin(["B", "C"]) | passed]
print(len(df) - len(pp), "B/C runs left out (every B and C run passed the gate, at the latest after the retry)")
t, n = S.conditional_logit(pp, "regression")
t
""")

md("### Protocol fidelity (B and C)")
code("S.fidelity_table(df)")

md("""
### Agent effort
`turns` is Claude Code's `num_turns` (tool round trips); `model replies` is what `--max-turns` counts
(see the 2026-11-09 deviation on the A′ limit). Notional cost is Claude Code's API-price estimate; the
runs used a Claude Pro subscription.
""")
code("S.effort_table(df)")

md("### Change size (graded source patch)")
code("S.change_size_table(df)")

md("""
### Complexity and duplication (secondary)
From `analysis/code_metrics.py`: each graded patch applied to the original files (from GitHub at the base
commit). *Complexity change*: total radon cyclomatic complexity of the patched `.py` files minus the
originals'. *Duplicated lines added*: substantive added lines (at least 12 characters, not a comment or a
bare keyword) that occur at least once more in the patched file. The reference (gold) patches are shown
as a yardstick.
""")
code("""
dm = S.code_metrics(df)
display(S.code_metrics_table(dm))
gold = S.gold_code_metrics(df.task.unique())
gold[["cc_delta", "substantive_lines_added", "dup_lines_added"]].agg(["mean", "median"]).rename_axis("gold patches, 71 tasks")
""")
code("""
# exploratory: within-task differences against A at removed (linear mixed model, random intercept per task)
pd.concat({c: S.mixed_linear(dm, c) for c in ("cc_delta", "dup_lines_added", "substantive_lines_added")}, axis=1)
""")

md("""
### Environment failures and re-runs
`n_env_failed`: stable tests that failed with the patch and also on the original code at grading time
(recorded, not counted as regressions). Re-runs: attempts that did not finish (crash, usage limit,
environment error), re-run per the pre-registration and not counted as failures.
""")
code("df.groupby(['level', 'condition'], observed=True).n_env_failed.agg(['sum', lambda s: (s > 0).mean()])")
code("S.reruns_table(df)")

md("""
### Blind review (§6)
80 successful runs at *removed* (20 per condition), scored 1–5 on four criteria by a Claude reviewer (all
80, one fresh call each) and by the author (a random 40), both blind to condition. Agreement: weighted
Cohen's kappa (quadratic weights). Packets and rubric: `review/`.
""")
code("""
import review_stats as R
claude, author = R.load_scores("claude"), R.load_scores("author")
if claude is None:
    print("not scored yet: run review/run_claude_review.py, and fill in review/scores_author.csv")
else:
    print(len(claude), "packets scored by Claude;", 0 if author is None else len(author), "by the author")
    display(R.by_condition(claude))
    if author is not None:
        display(R.agreement(claude, author))
        display(R.by_condition(author))
""")



nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}})
ExecutePreprocessor(timeout=1800, kernel_name="python3").preprocess(nb, {"metadata": {"path": str(HERE)}})
nbf.write(nb, HERE / "analysis.ipynb")
print("wrote", HERE / "analysis.ipynb")
