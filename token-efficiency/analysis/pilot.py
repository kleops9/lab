"""Pilot analysis: the pre-registered contrasts (§5) on the pilot runs, plus artifact use.
Uses no Claude usage. Run from the lab folder after analysis/collect.py:
  .venv/bin/python analysis/pilot.py
Exploratory only: the pilot is excluded from the confirmatory analysis.
"""

import json
import re
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))
from common import RUNS  # noqa: E402

warnings.filterwarnings("ignore")
TREAT = ["S", "T", "ST"]
SPEC = re.compile(r"SPEC\.md")
CHAR = re.compile(r"test_characterization")
TEST_RUN = re.compile(r"pytest|bin/test|runtests|manage\.py test|unittest")


def use(transcript):
    """Which artifact the run touched, and where in the run it first did so."""
    calls = []
    for line in open(transcript):
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "assistant":
            for b in ev["message"].get("content", []):
                if b.get("type") == "tool_use":
                    calls.append((b["name"], json.dumps(b.get("input") or {})))
    out = {"read_spec": False, "read_char": False, "first_call_spec": False, "first_call_char": False,
           "pos_spec": None, "pos_char": None}
    for i, (name, inp) in enumerate(calls):
        running = name == "Bash" and TEST_RUN.search(inp)
        if SPEC.search(inp) and not out["read_spec"]:
            out["read_spec"], out["pos_spec"] = True, i
        if CHAR.search(inp) and not running and not out["read_char"]:
            out["read_char"], out["pos_char"] = True, i
    out["first_call_spec"] = out["pos_spec"] == 0
    out["first_call_char"] = out["pos_char"] == 0
    out["n_calls"] = len(calls)
    return out


def contrasts(df, col, log1p=False):
    d = df.copy()
    d["y"] = np.log1p(d[col]) if log1p else np.log(d[col])
    d["condition"] = pd.Categorical(d["condition"], ["N"] + TREAT)
    fit = smf.mixedlm("y ~ condition", d, groups=d["task"]).fit(reml=True)
    rows = {}
    for c in TREAT:
        k = f"condition[T.{c}]"
        lo, hi = fit.conf_int().loc[k]
        rows[c] = (np.exp(fit.params[k]), np.exp(lo), np.exp(hi), fit.pvalues[k])
    return rows, np.sqrt(fit.scale)


def per_task_ratio(df, col):
    m = df.groupby(["task", "condition"])[col].apply(lambda s: np.log(s).mean()).unstack()
    return {c: (np.exp((m[c] - m["N"]).mean()), np.exp((m[c] - m["N"]).min()),
                np.exp((m[c] - m["N"]).max())) for c in TREAT}


def main():
    r = pd.read_csv(LAB / "results" / "runs.csv")
    r = r[r.split == "pilot"]
    u = pd.DataFrame([{"run": rid, **use(RUNS / rid / "transcript.jsonl")} for rid in r.run])
    r = r.merge(u, on="run")
    a = pd.read_csv(LAB / "results" / "artifacts.csv")
    order = ["N"] + TREAT
    g = r.groupby("condition")

    print("== Per condition ==")
    t = pd.DataFrame({
        "mean_tokens": g.total_tokens.mean(), "median_tokens": g.total_tokens.median(),
        "replies": g.replies.mean(), "chars_source": g.chars_source.mean(),
        "src_files_read": g.n_src_files_read.mean(), "carried_source": g.carried_source.mean(),
        "carried_artifact": g.carried_artifact.mean(), "resolved": g.resolved.mean(),
        "regression": g.regression.mean(), "cost": g.notional_cost_usd.mean(),
        "wall_s": g.wall_s.mean(), "turn_limit": g.hit_turn_limit.mean(),
    }).loc[order]
    print(t.round(3).to_string())

    for col, lp, label in [("total_tokens", False, "tokens"), ("chars_source", True, "source chars"),
                           ("replies", False, "replies"), ("notional_cost_usd", False, "cost")]:
        rows, sd = contrasts(r, col, lp)
        print(f"\n== Ratio to N, {label} (mixed model, 95% CI); residual SD {sd:.2f} ==")
        for c, (e, lo, hi, p) in rows.items():
            print(f"  {c}: {e:.2f} ({lo:.2f}-{hi:.2f}) p={p:.3f}")
    print("\n== Per-task ratio of geometric means, tokens (mean, min, max) ==")
    for c, (m, lo, hi) in per_task_ratio(r, "total_tokens").items():
        print(f"  {c}: {m:.2f} ({lo:.2f}-{hi:.2f})")

    print("\n== Artifact use ==")
    tr = r[r.condition.isin(TREAT)]
    gu = tr.groupby("condition")
    print(pd.DataFrame({
        "read_spec": gu.read_spec.sum(), "spec_first_call": gu.first_call_spec.sum(),
        "read_char": gu.read_char.sum(), "char_first_call": gu.first_call_char.sum(),
        "ran_char": gu.ran_char_tests.sum(), "char_pass_final": gu.char_pass_final.sum(),
        "edited_artifact": gu.artifacts_edited.apply(lambda s: (s > 0).sum()),
        "chars_artifact": gu.chars_artifact.mean().round(0), "n": gu.size(),
    }).loc[TREAT].to_string())

    print("\n== Tokens by whether the artifact was read (S: spec; T: tests; ST: either) ==")
    tr = tr.assign(read_any=np.where(tr.condition == "S", tr.read_spec,
                                     np.where(tr.condition == "T", tr.read_char, tr.read_spec | tr.read_char)))
    nmean = r[r.condition == "N"].groupby("task").total_tokens.apply(lambda s: np.log(s).mean())
    tr = tr.assign(log_ratio=np.log(tr.total_tokens) - tr.task.map(nmean))
    print(tr.groupby(["condition", "read_any"]).agg(
        n=("run", "size"), median_tokens=("total_tokens", "median"),
        ratio_to_task_N=("log_ratio", lambda s: np.exp(s.mean())),
        chars_source=("chars_source", "mean"), replies=("replies", "mean")).round(2).to_string())

    print("\n== Break-even (tasks an artifact must serve) ==")
    nm = r[r.condition == "N"].groupby("task").total_tokens.mean()
    for c, kind in [("S", "spec"), ("T", "tests")]:
        cm = r[r.condition == c].groupby("task").total_tokens.mean()
        cost = a[a.kind == kind].set_index("task").total_tokens
        saving = nm - cm
        k = (cost / saving)[saving > 0]
        print(f"  {c}: saves tokens on {len(k)}/{len(saving)} tasks; median k there {k.median():.1f}"
              if len(k) else f"  {c}: saves tokens on 0/{len(saving)} tasks")


if __name__ == "__main__":
    main()
