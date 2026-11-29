"""Sensitivity checks added after publication (2026-11-29). Post hoc: not part of the pre-registered analysis.
1. H3: success differences from N by task (the GLMM treats the runs of a cell as independent given the task, so it
   leaves out effects of the artifact that vary between tasks).
2. Break-even: the interval of the mean saving per run under each condition.
3. H1: source characters with two classifier errors of reading.py corrected (output of Python programs counted as
   source; reads of paths with "pytest" in them counted as test runs). reading.py itself is unchanged.
Uses no Claude usage. Run from the lab folder after analysis/collect.py (part 3 needs runs/):
  .venv/bin/python analysis/sensitivity.py
"""

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "analysis"))
import reading  # noqa: E402
from main import ORDER, RUNS, TREAT, lmm, ratios, table  # noqa: E402

BOOT, SEED = 20000, 0


def boot_means(d, rng):
    d = np.asarray(d, float)
    return d[rng.integers(0, len(d), (BOOT, len(d)))].mean(1)


def success(r, rng):
    p = r.assign(resolved=r.resolved.astype(int)).groupby(["task", "condition"]).resolved.mean().unstack()
    rows = []
    for c in TREAT:
        d = p[c] - p["N"]
        half = stats.t.ppf(0.95, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))
        rows.append({"condition": c, "diff": d.mean(), "paired_t_lower": d.mean() - half,
                     "bootstrap_lower": np.quantile(boot_means(d, rng), 0.05),
                     "tasks_better": int((d > 0).sum()), "tasks_worse": int((d < 0).sum())})
    return pd.DataFrame(rows).set_index("condition")


def saving(r, rng):
    m = r.groupby(["task", "condition"]).total_tokens.mean().unstack()
    rows = []
    for c in TREAT:
        d = m["N"] - m[c]
        lo, hi = np.quantile(boot_means(d, rng), [0.025, 0.975])
        rows.append({"condition": c, "mean_saving": d.mean(), "ci_low": lo, "ci_high": hi})
    return pd.DataFrame(rows).set_index("condition")


def program(cmd):
    """The first program of a shell command, behind cd, ./t, bash -c and variable assignments."""
    for prefix in (r"^cd [^;&]+(&&|;)\s*", r"^\./t\s+", r"^(bash|sh) -l?c\s+['\"]", r"^(\w+=\S+\s+)+"):
        cmd = re.sub(prefix, "", cmd.strip())
    return (cmd.split() or [""])[0]


def corrections(transcript):
    """(characters of program output counted as source, characters of source counted as test runs)"""
    calls, python, missed = {}, 0, 0
    for line in open(transcript):
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev.get("message"), dict) or not isinstance(ev["message"].get("content"), list):
            continue
        for b in ev["message"]["content"]:
            if b.get("type") == "tool_use" and b["name"] == "Bash":
                calls[b["id"]] = b["input"].get("command", "")
            elif b.get("type") == "tool_result" and b.get("tool_use_id") in calls:
                cmd = calls[b["tool_use_id"]]
                cat, prog = reading.classify("Bash", {"command": cmd})[0], program(cmd)
                size = len(reading.result_text(b))
                if cat == "source" and re.match(r"python|pytest", prog):
                    python += size
                elif (cat == "test_run" and prog in ("grep", "sed", "cat", "head", "tail", "ls", "find", "nl", "awk")
                      and not reading.ARTIFACT_IN_CMD.search(cmd)):
                    missed += size
    return python, missed


def main():
    r = pd.read_csv(LAB / "results" / "runs.csv")
    r = r[r.split == "main"].copy()
    rng = np.random.default_rng(SEED)
    print("== H3: difference in success from N by task, one-sided 95% lower bounds (margin -5 points) ==")
    print(table(success(r, rng)))
    print("\n== Mean saving in tokens per run against N, 95% interval from resampling tasks ==")
    print(table(saving(r, rng), "{:.0f}"))
    c = np.array([corrections(RUNS / run / "transcript.jsonl") for run in r.run])
    r["chars_corrected"] = r.chars_source - c[:, 0] + c[:, 1]
    print("\n== H1 with the classifier errors corrected: source characters, ratio to N, Holm across 3 ==")
    print(f"runs changed: {(c.sum(1) > 0).mean():.0%}")
    print(table(r.groupby("condition").chars_corrected.mean().loc[ORDER].to_frame(), "{:.0f}"))
    print(table(ratios(lmm(r, "chars_corrected", log1p=True), TREAT)))


if __name__ == "__main__":
    main()
