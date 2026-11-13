"""The pre-registered analysis (prereg §5) and the exploratory summaries, on results/runs.csv."""

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import glmm

ROOT = Path(__file__).resolve().parent.parent
COND_ORDER = ["A", "A′", "B", "C"]


def load():
    df = pd.read_csv(ROOT / "results" / "runs.csv")
    df["condition"] = pd.Categorical(df.condition, COND_ORDER)
    return df


# ------------------------------------------------------------------ design matrices
def design_full(df):
    """outcome ~ condition * coverage, A and *removed* as reference. At *present* only A and B were
    run, so the estimable interaction is B × present."""
    present = (df.level == "present").astype(float)
    return pd.DataFrame({
        "Intercept": 1.0,
        "A′": (df.condition == "A′").astype(float),
        "B": (df.condition == "B").astype(float),
        "C": (df.condition == "C").astype(float),
        "present": present,
        "B:present": (df.condition == "B").astype(float) * present,
    }, index=df.index)


def h2_data(df):
    """The 36 tasks run at both levels, conditions A and B."""
    both = df[df.level == "present"].task.unique()
    return df[df.task.isin(both) & df.condition.isin(["A", "B"])]


def design_h2(d):
    present = (d.level == "present").astype(float)
    b = (d.condition == "B").astype(float)
    return pd.DataFrame({"Intercept": 1.0, "B": b, "present": present, "B:present": b * present}, index=d.index)


def holm(pvals):
    """Holm-adjusted p-values, same order as given."""
    p = np.asarray(pvals, float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (len(p) - rank) * p[i])
        adj[i] = min(1.0, running)
    return adj


# ------------------------------------------------------------------ confirmatory
def fit_full(df, outcome):
    return glmm.fit(design_full(df), df[outcome].astype(int), df.task)


def h1(fit_reg):
    """B − A and B − A′ at *removed*, on the log-odds scale, Holm across the two."""
    rows = {"B − A": fit_reg.contrast({"B": 1}), "B − A′": fit_reg.contrast({"B": 1, "A′": -1})}
    t = pd.DataFrame(rows).T
    t["p_holm"] = holm(t.p)
    return t


def h2(df, outcome="regression"):
    d = h2_data(df)
    f = glmm.fit(design_h2(d), d[outcome].astype(int), d.task)
    return f, pd.Series(f.contrast({"B:present": 1}))


def row(cond, level):
    x = dict.fromkeys(["Intercept", "A′", "B", "C", "present", "B:present"], 0.0)
    x["Intercept"] = 1.0
    if cond in ("A′", "B", "C"):
        x[cond] = 1.0
    if level == "present":
        x["present"] = 1.0
        x["B:present"] = float(cond == "B")
    return np.array([list(x.values())])


def h3(fit_succ, margin=-0.05, level="removed"):
    """Non-inferiority of B against A in success: population-averaged difference in probability,
    one-sided 95% lower bound (delta method) against a margin of -5 points."""
    diff, se = glmm.marginal_diff(fit_succ, row("B", level), row("A", level))
    lower = diff - stats.norm.ppf(0.95) * se
    return {"level": level, "p_A": fit_succ.marginal_prob(row("A", level)),
            "p_B": fit_succ.marginal_prob(row("B", level)), "diff": diff, "se": se,
            "lower_95_one_sided": lower, "margin": margin, "non_inferior": lower > margin}


def wilcoxon_regression(df, a="A", b="B", level="removed"):
    """Robustness: per-task regression rate, b against a, Wilcoxon signed-rank (ties at zero dropped,
    the default; the number of tasks with any difference is reported)."""
    d = df[df.level == level]
    rates = d[d.condition.isin([a, b])].groupby(["task", "condition"], observed=True).regression.mean().unstack()
    diff = rates[b] - rates[a]
    nz = diff[diff != 0]
    res = stats.wilcoxon(nz) if len(nz) else None
    return {"tasks": len(diff), "tasks_with_difference": len(nz), "b_lower": int((nz < 0).sum()),
            "b_higher": int((nz > 0).sum()), "mean_rate_diff": diff.mean(),
            "W": res.statistic if res else np.nan, "p": res.pvalue if res else np.nan}


# ------------------------------------------------------------------ descriptive
def cluster_bootstrap_rate(df, col, by=("level", "condition"), n=2000, seed=0):
    """Rate per cell with a 95% interval from resampling tasks (runs stay with their task)."""
    rng = np.random.default_rng(seed)
    out = []
    for key, d in df.groupby(list(by), observed=True):
        per_task = d.groupby("task")[col].agg(["sum", "count"])
        s, c = per_task["sum"].to_numpy(), per_task["count"].to_numpy()
        idx = rng.integers(0, len(s), (n, len(s)))
        boots = s[idx].sum(1) / c[idx].sum(1)
        out.append(dict(zip(by, key)) | {"n_runs": int(c.sum()), "n_tasks": len(s), "rate": s.sum() / c.sum(),
                                          "ci_low": np.quantile(boots, 0.025), "ci_high": np.quantile(boots, 0.975)})
    return pd.DataFrame(out)


def cell_table(df):
    g = df.groupby(["level", "condition"], observed=True)
    return pd.DataFrame({
        "runs": g.size(),
        "tasks": g.task.nunique(),
        "success": g.resolved.mean(),
        "regression": g.regression.mean(),
        "regressed tests (mean)": g.n_regressed.mean(),
        "P2P regression": g.p2p_regression.mean(),
        "tasks with ≥1 regression": g.apply(lambda d: d.groupby("task").regression.any().mean()),
    })


def effort_table(df):
    g = df.groupby(["level", "condition"], observed=True)
    return pd.DataFrame({
        "turns (num_turns)": g.turns.mean(),
        "model replies": g.replies.mean(),
        "output tokens": g.output_tokens.mean(),
        "input tokens (incl. cache)": g.input_tokens.mean(),
        "notional cost $": g.notional_cost_usd.mean(),
        "wall time min": g.wall_s.mean() / 60,
        "hit turn limit": g.hit_turn_limit.mean(),
    })


def fidelity_table(df):
    d = df[df.condition.isin(["B", "C"])]
    g = d.groupby(["level", "condition"], observed=True)
    after = d.gate_pass_first.astype(bool) | d.gate_pass_after_retry.fillna(False).astype(bool)
    return pd.DataFrame({
        "gate pass, first try": g.gate_pass_first.mean(),
        "gate pass, after retry": after.groupby([d.level, d.condition], observed=True).mean(),
        "char tests pass on original": g.char_pass_base.mean(),
        "char tests pass on final": g.char_pass_final.mean(),
        "runs with phase-1 files reverted": (d.n_phase1_reverted > 0).groupby([d.level, d.condition], observed=True).mean(),
    })


def change_size_table(df):
    g = df.groupby(["level", "condition"], observed=True)
    return pd.DataFrame({"files touched": g.files_touched.mean(), "lines added": g.lines_added.mean(),
                         "lines removed": g.lines_removed.mean(),
                         "median lines changed": g.apply(lambda d: (d.lines_added + d.lines_removed).median())})


def reruns_table(df):
    rr = pd.read_csv(ROOT / "results" / "reruns.csv")
    rr = rr.merge(df[["run", "level", "condition"]], on="run")
    t = rr.pivot_table(index=["level", "condition"], columns="reason", values="attempts", aggfunc="sum",
                       fill_value=0, observed=True)
    t["runs affected"] = rr.groupby(["level", "condition"], observed=True).run.nunique()
    return t


# ------------------------------------------------------------------ sensitivity (added after the main run)
def lr_tests_h1(df, outcome="regression"):
    """Likelihood-ratio versions of the H1 contrasts: refit with B = A (drop the B column) and with
    B = A′ (one shared column), compare log-likelihoods (chi-square, 1 df). Less sensitive than Wald
    tests when the task variance is very large."""
    X = design_full(df)
    y, g = df[outcome].astype(int), df.task
    full = glmm.fit(X, y, g)
    b_eq_a = glmm.fit(X.drop(columns="B"), y, g)
    X2 = X.drop(columns=["A′", "B"]).assign(**{"A′ or B": X["A′"] + X["B"]})
    b_eq_ap = glmm.fit(X2, y, g)
    rows = {}
    for name, restricted in (("B − A", b_eq_a), ("B − A′", b_eq_ap)):
        lr = max(0.0, 2 * (full.loglik - restricted.loglik))
        rows[name] = {"LR": lr, "p": stats.chi2.sf(lr, 1)}
    t = pd.DataFrame(rows).T
    t["p_holm"] = holm(t.p)
    return t


def conditional_logit(df, outcome="regression", level="removed"):
    """Within-task (fixed-effects) logistic regression of outcome on condition, A as reference.
    Tasks with the same outcome in every run drop out, so no task variance has to be estimated."""
    from statsmodels.discrete.conditional_models import ConditionalLogit
    d = df[df.level == level]
    X = pd.DataFrame({c: (d.condition == c).astype(float) for c in ["A′", "B", "C"] if (d.condition == c).any()})
    res = ConditionalLogit(d[outcome].astype(int).to_numpy(), X.to_numpy(), groups=d.task.to_numpy()).fit(disp=0)
    out = pd.DataFrame({"estimate": res.params, "se": res.bse, "p": res.pvalues, "odds_ratio": np.exp(res.params)},
                       index=X.columns)
    informative = d.groupby("task")[outcome].nunique().gt(1).sum()
    # B − A′ from the same fit
    if "A′" in X:
        i, j = list(X.columns).index("B"), list(X.columns).index("A′")
        v = np.zeros(len(X.columns)); v[i], v[j] = 1, -1
        est, se = v @ res.params, np.sqrt(v @ res.cov_params() @ v)
        out.loc["B − A′"] = [est, se, 2 * stats.norm.sf(abs(est / se)), np.exp(est)]
    return out, int(informative)


def task_patterns(df, outcome="regression", level="removed"):
    d = df[df.level == level]
    t = d.groupby(["task", "condition"], observed=True)[outcome].sum().unstack()
    return t[t.sum(axis=1) > 0]


# ------------------------------------------------------------------ code metrics (secondary)
def code_metrics(df):
    cm = pd.read_csv(ROOT / "results" / "code_metrics.csv")
    return df.merge(cm, on="run")


def code_metrics_table(d):
    g = d.groupby(["level", "condition"], observed=True)
    return pd.DataFrame({
        "complexity change (mean)": g.cc_delta.mean(),
        "complexity change (median)": g.cc_delta.median(),
        "substantive lines added": g.substantive_lines_added.mean(),
        "duplicated lines added": g.dup_lines_added.mean(),
        "runs with any duplicated line": g.dup_lines_added.apply(lambda s: (s > 0).mean()),
    })


def gold_code_metrics(tasks):
    """The same metrics for the reference (gold) patches of the given tasks, as a yardstick."""
    import json
    import code_metrics as M
    rows = {json.loads(l)["instance_id"]: json.loads(l) for l in (ROOT / "tasks/complex/dataset.jsonl").open()}
    return pd.DataFrame([{"task": t, **M.run_metrics(rows[t]["patch"], rows[t]["repo"], rows[t]["base_commit"])}
                         for t in tasks])


def mixed_linear(d, col, level="removed"):
    """Exploratory: col ~ condition + (1 | task), linear mixed model (statsmodels), A as reference."""
    import statsmodels.formula.api as smf
    x = d[d.level == level].assign(cond=lambda t: t.condition.astype(str).replace({"A′": "Aprime"}))
    res = smf.mixedlm(f"{col} ~ C(cond, Treatment('A'))", x, groups=x.task).fit(reml=True)
    t = pd.DataFrame({"estimate": res.fe_params, "se": res.bse_fe, "p": res.pvalues[res.fe_params.index]})
    t.index = [i.replace("C(cond, Treatment('A'))[T.", "").replace("]", "").replace("Aprime", "A′") for i in t.index]
    return t
