"""Main-run analysis: the pre-registered tests (§5), then the exploratory outcomes (§2).
Uses no Claude usage. Run from the lab folder after analysis/collect.py:
  .venv/bin/python analysis/main.py
"""

import re
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))
sys.path.insert(0, str(LAB / "analysis"))
sys.path.insert(0, str(LAB.parent / "characterisation-tests" / "analysis"))
import glmm  # noqa: E402  characterisation-tests' GLMM (adaptive Gauss-Hermite)
from common import RUNS  # noqa: E402
from pilot import use  # noqa: E402

warnings.filterwarnings("ignore")
TREAT = ["S", "T", "ST"]
ORDER = ["N"] + TREAT


def holm(p):
    """Holm-adjusted p-values, in the input order."""
    p = np.asarray(p, float)
    idx = np.argsort(p)
    adj = np.empty_like(p)
    run = 0.0
    for rank, i in enumerate(idx):
        run = max(run, (len(p) - rank) * p[i])
        adj[i] = min(1.0, run)
    return adj


def lmm(df, col, log1p=False, ref="N", levels=ORDER):
    d = df[df.condition.isin(levels)].copy()
    d["y"] = np.log1p(d[col]) if log1p else np.log(d[col])
    d["condition"] = pd.Categorical(d["condition"], [ref] + [c for c in levels if c != ref])
    return smf.mixedlm("y ~ condition", d, groups=d["task"]).fit(reml=True)


def ratios(fit, conds, adjust=True):
    ci = fit.conf_int()
    out = []
    for c in conds:
        k = f"condition[T.{c}]"
        out.append({"condition": c, "ratio": np.exp(fit.params[k]), "ci_low": np.exp(ci.loc[k, 0]),
                    "ci_high": np.exp(ci.loc[k, 1]), "p": fit.pvalues[k]})
    t = pd.DataFrame(out).set_index("condition")
    if adjust:
        t["p_holm"] = holm(t.p)
    return t


def design(df):
    return pd.DataFrame({"Intercept": 1.0, **{c: (df.condition == c).astype(float) for c in TREAT}})


def onehot(cond):
    return np.array([[1.0] + [float(cond == c) for c in TREAT]])


def h3(df, margin=-0.05):
    f = glmm.fit(design(df), df.resolved.astype(int), df.task)
    rows = []
    for c in TREAT:
        diff, se = glmm.marginal_diff(f, onehot(c), onehot("N"))
        lower = diff - stats.norm.ppf(0.95) * se
        rows.append({"condition": c, "p_N": f.marginal_prob(onehot("N")), "p_cond": f.marginal_prob(onehot(c)),
                     "diff": diff, "se": se, "lower_95_one_sided": lower, "non_inferior": lower > margin})
    return pd.DataFrame(rows).set_index("condition"), f


def wilcoxon(df, col="total_tokens"):
    m = df.groupby(["task", "condition"])[col].apply(lambda s: np.log(s).mean()).unstack()
    rows = []
    for c in TREAT:
        d = (m[c] - m["N"]).dropna()
        w = stats.wilcoxon(d)
        rows.append({"condition": c, "tasks": len(d), "lower_than_N": int((d < 0).sum()),
                     "median_ratio": np.exp(d.median()), "W": w.statistic, "p": w.pvalue})
    return pd.DataFrame(rows).set_index("condition")


def break_even(df, art):
    nm = df[df.condition == "N"].groupby("task").total_tokens.mean()
    cost = {"S": art[art.kind == "spec"].set_index("task").total_tokens,
            "T": art[art.kind == "tests"].set_index("task").total_tokens}
    cost["ST"] = cost["S"] + cost["T"]
    rows = []
    for c in TREAT:
        cm = df[df.condition == c].groupby("task").total_tokens.mean()
        saving = (nm - cm).dropna()
        k = (cost[c].reindex(saving.index) / saving)[saving > 0]
        rows.append({"condition": c, "tasks": len(saving), "saves": len(k),
                     "share_no_saving": 1 - len(k) / len(saving),
                     "median_k_where_saves": k.median() if len(k) else np.nan,
                     "k_le_5": int((k <= 5).sum()), "k_le_10": int((k <= 10).sum()),
                     "mean_artifact_tokens": cost[c].reindex(saving.index).mean(),
                     "mean_saving_per_task": saving.mean()})
    return pd.DataFrame(rows).set_index("condition")


def reruns():
    """Runs that stopped at a usage limit or crashed and were run again (§5 'Missing runs')."""
    log = (LAB / "logs" / "main.log").read_text().splitlines()
    hit = {}
    for prev, line in zip(log, log[1:]):
        m = re.match(r"\[\d\d:\d\d\] (\S+__(N|S|T|ST)__r\d)$", prev)
        if m and re.match(r"\s+(limited|crashed)", line):
            hit.setdefault(m.group(2), set()).add(m.group(1))
    return {c: len(hit.get(c, ())) for c in ORDER}


def table(t, fmt="{:.3f}"):
    return t.to_string(float_format=lambda x: fmt.format(x))


def main():
    r = pd.read_csv(LAB / "results" / "runs.csv")
    r = r[r.split == "main"].copy()
    a = pd.read_csv(LAB / "results" / "artifacts.csv")
    a = a[a.task.isin(r.task.unique())]
    u = pd.DataFrame([{"run": rid, **use(RUNS / rid / "transcript.jsonl")} for rid in r.run])
    r = r.merge(u, on="run")
    g = r.groupby("condition")
    print(f"Main run: {len(r)} runs, {r.task.nunique()} tasks, {len(a)} artifacts. "
          f"Runs per condition: {g.size().loc[ORDER].to_dict()}. Re-run after a limit or crash: {reruns()}")
    print(f"Grade status: {r.swe_status.value_counts().to_dict()}")

    print("\n== Per condition ==")
    print(table(pd.DataFrame({
        "mean_tokens": g.total_tokens.mean(), "median_tokens": g.total_tokens.median(),
        "replies": g.replies.mean(), "turns": g.turns.mean(), "chars_source": g.chars_source.mean(),
        "median_chars_source": g.chars_source.median(), "src_files_read": g.n_src_files_read.mean(),
        "carried_source": g.carried_source.mean(), "carried_artifact": g.carried_artifact.mean(),
        "carried_tests": g.carried_tests.mean(), "carried_test_run": g.carried_test_run.mean(),
        "resolved": g.resolved.mean(), "regression": g.regression.mean(),
        "cost": g.notional_cost_usd.mean(), "wall_s": g.wall_s.mean(), "turn_limit": g.hit_turn_limit.mean(),
    }).loc[ORDER]))

    print("\n== H2 (confirmatory): total tokens, ratio of geometric means to N, Holm across 3 ==")
    f2 = lmm(r, "total_tokens")
    print(table(ratios(f2, TREAT)))
    print(f"residual SD {np.sqrt(f2.scale):.3f}, task SD {np.sqrt(f2.cov_re.iloc[0, 0]):.3f}")

    print("\n== H1 (confirmatory): source characters read, log(1+x), Holm across 3 ==")
    f1 = lmm(r, "chars_source", log1p=True)
    print(table(ratios(f1, TREAT)))

    print("\n== H3 (confirmatory): resolved, GLMM, population-averaged difference from N, margin -5 points ==")
    t3, f3 = h3(r)
    print(table(t3))
    print(f"GLMM converged={f3.converged}, task SD (logit) {f3.sigma:.2f}")

    print("\n== Robustness: per-task Wilcoxon signed-rank, mean log tokens vs N ==")
    print(table(wilcoxon(r)))

    print("\n== Break-even: k = artifact tokens / (N mean - condition mean), per task ==")
    print(table(break_even(r, a), "{:.2f}"))

    print("\n== Exploratory: ST against S and against T (tokens; source chars) ==")
    for ref in ["S", "T"]:
        lv = ["N", "S", "T", "ST"]
        print(f"  ref {ref}, tokens:", table(ratios(lmm(r, "total_tokens", ref=ref, levels=lv), ["ST"], False)).split("\n")[-1])
        print(f"  ref {ref}, source:", table(ratios(lmm(r, "chars_source", True, ref=ref, levels=lv), ["ST"], False)).split("\n")[-1])

    print("\n== Exploratory: other outcomes, ratio to N (unadjusted) ==")
    for col, lp in [("replies", False), ("turns", False), ("notional_cost_usd", False), ("wall_s", False),
                    ("n_src_files_read", True), ("carried_source", True)]:
        t = ratios(lmm(r, col, lp), TREAT, False)
        print(f"  {col:<18}" + "  ".join(f"{c} {t.ratio[c]:.2f} ({t.ci_low[c]:.2f}-{t.ci_high[c]:.2f})" for c in TREAT))

    print("\n== Exploratory: regression on the broader suite, GLMM odds ratio vs N ==")
    rg = r[r.regression.notna()]
    fr = glmm.fit(design(rg), rg.regression.astype(int), rg.task)
    print(table(fr.table().loc[TREAT, ["odds_ratio", "p"]]))
    print("runs with a regression:", rg.groupby("condition").regression.sum().loc[ORDER].to_dict(),
          "| tasks where every run regressed:", int((rg.groupby("task").regression.mean() == 1).sum()))

    print("\n== Artifact use ==")
    tr = r[r.condition.isin(TREAT)].copy()
    gu = tr.groupby("condition")
    print(pd.DataFrame({
        "n": gu.size(), "read_spec": gu.read_spec.sum(), "spec_first_call": gu.first_call_spec.sum(),
        "read_char": gu.read_char.sum(), "ran_char": gu.ran_char_tests.sum(),
        "char_pass_final": gu.char_pass_final.sum(),
        "edited_artifact": gu.artifacts_edited.apply(lambda s: (s > 0).sum()),
        "mean_chars_artifact": gu.chars_artifact.mean().round(0),
    }).loc[TREAT].to_string())

    print("\n== Tokens and source reading by whether the artifact was read (S: spec; T: tests; ST: either) ==")
    tr["read_any"] = np.where(tr.condition == "S", tr.read_spec,
                              np.where(tr.condition == "T", tr.read_char, tr.read_spec | tr.read_char))
    nlog = r[r.condition == "N"].groupby("task").total_tokens.apply(lambda s: np.log(s).mean())
    nsrc = r[r.condition == "N"].groupby("task").chars_source.apply(lambda s: np.log1p(s).mean())
    tr["tok_ratio"] = np.log(tr.total_tokens) - tr.task.map(nlog)
    tr["src_ratio"] = np.log1p(tr.chars_source) - tr.task.map(nsrc)
    print(tr.groupby(["condition", "read_any"]).agg(
        n=("run", "size"), ratio_tokens_to_task_N=("tok_ratio", lambda s: np.exp(s.mean())),
        ratio_source_to_task_N=("src_ratio", lambda s: np.exp(s.mean())),
        resolved=("resolved", "mean")).round(2).to_string())

    print("\n== Artifacts ==")
    print(a.groupby("kind").agg(n=("task", "size"), tokens_mean=("total_tokens", "mean"),
                                tokens_median=("total_tokens", "median"), tokens_max=("total_tokens", "max"),
                                cost_mean=("notional_cost_usd", "mean"), words=("words", "mean"),
                                lines=("lines", "mean"), gate_first=("gate_pass_first", "mean"),
                                second_attempt=("attempt", lambda s: int((s > 1).sum()))).round(2).to_string())
    big = a[a.kind == "spec"]
    print(f"specs over 1,875 words (1,500 + 25%): {(big.words > 1875).sum()}/{len(big)}")

    print("\n== Exploratory: tokens by repository, ratio of geometric means to N ==")
    m = r.groupby(["repo", "task", "condition"]).total_tokens.apply(lambda s: np.log(s).mean()).unstack()
    rep = pd.DataFrame({c: (m[c] - m["N"]).groupby("repo").mean().pipe(np.exp) for c in TREAT})
    rep["tasks"] = m.groupby("repo").size()
    print(table(rep, "{:.2f}"))

    print("\n== Exploratory: token ratio vs artifact size (Spearman, per task) ==")
    mt = r.groupby(["task", "condition"]).total_tokens.apply(lambda s: np.log(s).mean()).unstack()
    for c, kind, sz in [("S", "spec", "words"), ("T", "tests", "lines")]:
        s = a[a.kind == kind].set_index("task")[sz]
        d = (mt[c] - mt["N"]).reindex(s.index)
        rho, p = stats.spearmanr(s, d, nan_policy="omit")
        print(f"  {c}: rho={rho:.2f} p={p:.3f} ({sz})")

    figure(r, ratios(f2, TREAT), ratios(f1, TREAT))


def figure(r, tok, src, seed=0):
    """results/fig_ratios.png: token and source-reading ratios to N (mixed model, 95% CI), and
    task success per condition (95% interval from resampling tasks). Same style as
    characterisation-tests' fig_rates.png."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    blue = "#3b5b92"
    rng = np.random.default_rng(seed)
    tasks = r.task.unique()
    per = r.groupby(["task", "condition"]).resolved.mean().unstack()
    boot = np.array([per.loc[rng.choice(tasks, len(tasks))].mean() for _ in range(2000)])
    succ = pd.DataFrame({"rate": per.mean(), "ci_low": np.percentile(boot, 2.5, 0),
                         "ci_high": np.percentile(boot, 97.5, 0)}, index=per.columns).loc[ORDER]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.6))
    for ax, t, title in ((axes[0], tok, "Total tokens, ratio to N"), (axes[1], src, "Source code read, ratio to N")):
        ax.axhline(1, color="#999999", lw=1)
        ax.errorbar(range(len(t)), t.ratio, yerr=[t.ratio - t.ci_low, t.ci_high - t.ratio], fmt="o",
                    capsize=4, color=blue)
        ax.set_xticks(range(len(t)), t.index)
        ax.set_xlim(-0.5, len(t) - 0.5)
        ax.set_ylim(0.8, 1.3)
        ax.set_title(title)
        ax.grid(axis="y", alpha=.3)
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.1f}×"))
    ax = axes[2]
    ax.errorbar(range(4), succ.rate, yerr=[succ.rate - succ.ci_low, succ.ci_high - succ.rate], fmt="o",
                capsize=4, color=blue)
    ax.set_xticks(range(4), succ.index)
    ax.set_title("Task success")
    ax.set_ylim(0, 0.8)
    ax.grid(axis="y", alpha=.3)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0%}"))
    fig.suptitle("Ratios: mixed model, 95% CI. Success: rate per run, 95% interval from resampling tasks",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(LAB / "results" / "fig_ratios.png", dpi=150)


if __name__ == "__main__":
    main()
