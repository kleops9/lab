"""Headroom check (prereg/headroom.md): N without the directory line (N0) against the main study's N.
Uses no Claude usage. Run from the lab folder after analysis/collect.py:
  .venv/bin/python analysis/headroom.py
"""

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

LAB = Path(__file__).resolve().parent.parent
warnings.filterwarnings("ignore")


def ratio(d, col, log1p=False):
    d = d.copy()
    d["y"] = np.log1p(d[col]) if log1p else np.log(d[col])
    d["condition"] = pd.Categorical(d.condition, ["N", "N0"])
    f = smf.mixedlm("y ~ condition", d, groups=d["task"]).fit(reml=True)
    k = "condition[T.N0]"
    lo, hi = f.conf_int().loc[k]
    return np.exp(f.params[k]), np.exp(lo), np.exp(hi), f.pvalues[k]


def main():
    r = pd.read_csv(LAB / "results" / "runs.csv")
    n0 = r[r.split == "headroom"]
    n = r[(r.split == "main") & (r.condition == "N") & r.task.isin(n0.task)]
    d = pd.concat([n, n0])
    d["carried_source_share"] = d.carried_source / d.total_tokens
    print(f"N0: {len(n0)} runs on {n0.task.nunique()} tasks; N: {len(n)} runs on the same tasks")

    g = d.groupby("condition")
    print("\n== Means per run ==")
    print(pd.DataFrame({
        "mean_tokens": g.total_tokens.mean(), "median_tokens": g.total_tokens.median(),
        "chars_source": g.chars_source.mean(), "median_chars_source": g.chars_source.median(),
        "src_files_read": g.n_src_files_read.mean(), "carried_source": g.carried_source.mean(),
        "carried_source_share": g.carried_source_share.mean(), "replies": g.replies.mean(),
        "turns": g.turns.mean(), "cost": g.notional_cost_usd.mean(), "resolved": g.resolved.mean(),
        "turn_limit": g.hit_turn_limit.mean(),
    }).loc[["N", "N0"]].round(3).T.to_string())

    print("\n== Ratio N0/N (mixed model, 95% CI) ==")
    rows = {}
    for col, lp in [("total_tokens", False), ("chars_source", True), ("n_src_files_read", True),
                    ("carried_source", True), ("replies", False), ("notional_cost_usd", False)]:
        rows[col] = ratio(d, col, lp)
        e, lo, hi, p = rows[col]
        print(f"  {col:<18} {e:.2f} ({lo:.2f}-{hi:.2f})  p={p:.3g}")

    m = d.groupby(["task", "condition"]).total_tokens.apply(lambda s: np.log(s).mean()).unstack().dropna()
    diff = m["N0"] - m["N"]
    print(f"\nPer task: N0 used more tokens on {(diff > 0).sum()}/{len(diff)} tasks; "
          f"median ratio {np.exp(diff.median()):.2f}; range {np.exp(diff.min()):.2f}-{np.exp(diff.max()):.2f}")
    print("Largest N0/N ratios:", ", ".join(f"{t.split('__')[1]} {np.exp(v):.2f}"
                                           for t, v in diff.sort_values().tail(5)[::-1].items()))

    e, lo, hi, _ = rows["total_tokens"]
    if e >= 1.25 and lo > 1:
        verdict = "room for a spec: plan a full experiment 3 without the directory line"
    elif e <= 1.10:
        verdict = "little room: the issue already locates the code"
    else:
        verdict = "unclear: decide with source reading and the carried-source share"
    print(f"\nDecision rule (prereg/headroom.md): token ratio {e:.2f} (CI {lo:.2f}-{hi:.2f}) -> {verdict}")


if __name__ == "__main__":
    main()
