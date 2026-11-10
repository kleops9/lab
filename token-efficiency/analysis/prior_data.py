"""What the characterisation-tests main run (same model, same 71 tasks) says before this study
starts: how much of an agent's token use is code reading, whether tests sitting in the repo
change it, and how noisy token counts are (for power). Uses no Claude usage.
  ../characterisation-tests/.venv/bin/python analysis/prior_data.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

LAB = Path(__file__).resolve().parent.parent
PRIOR = LAB.parent / "characterisation-tests"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from reading import CATS, measure  # noqa: E402

runs = pd.read_csv(PRIOR / "results" / "runs.csv")
d = runs.merge(pd.DataFrame([{"run": r, **measure(PRIOR / "runs_complex" / r / "transcript.jsonl")}
                             for r in runs.run]), on="run", suffixes=("", "_m"))
# input_tokens in runs.csv already includes cache reads and writes
d["total_tokens"] = d.input_tokens + d.output_tokens
d.to_csv(LAB / "results" / "prior_runs.csv", index=False)

print("## Effort and reading by condition (means)")
cols = ["total_tokens", "replies", "chars_source", "n_src_files_read", "calls_tests", "chars_test_run"]
print(d.groupby(["level", "condition"])[cols].mean().round(1).to_string())
print("\nmedian total tokens:", d.groupby(["level", "condition"]).total_tokens.median().to_dict())

a = d[(d.condition == "A") & (d.level == "removed")]
print(f"\n## Where condition A's tokens go (removed, {len(a)} runs)")
fixed = a.total_tokens - a.output_tokens - sum(a[f"carried_{c}"] for c in CATS)
for name, v in [("prompt and history re-sent each call", fixed), ("output", a.output_tokens),
                *[(f"carried tool output: {c}", a[f"carried_{c}"]) for c in CATS]]:
    print(f"  {name:40s} {(v / a.total_tokens).mean():6.1%}")
print(f"  correlation of log tokens with replies: {np.corrcoef(np.log(a.total_tokens), a.replies)[0, 1]:.2f}, "
      f"with source chars read: {np.corrcoef(np.log(a.total_tokens), np.log1p(a.chars_source))[0, 1]:.2f}")

print("\n## Tests present vs removed, condition A, the 36 tasks run at both levels")
both = d[d.task.isin(d[d.level == "present"].task.unique()) & (d.condition == "A")]
m = both.groupby(["task", "level"])[["total_tokens", "replies", "chars_source", "calls_tests"]].mean().unstack("level")
for c in ["total_tokens", "replies", "chars_source", "calls_tests"]:
    r = (m[(c, "present")] + 1) / (m[(c, "removed")] + 1)
    print(f"  {c:14s} removed {m[(c, 'removed')].mean():9.1f}  present {m[(c, 'present')].mean():9.1f}  "
          f"median per-task ratio {r.median():.2f}")
print(f"  A runs at present that read any test file: {(both[both.level == 'present'].calls_tests > 0).mean():.0%}")

print("\n## Noise in log tokens (condition A, removed) and detectable effect")
a = a.assign(lt=np.log(a.total_tokens))
within = np.sqrt(a.groupby("task").lt.var().mean())
between = a.groupby("task").lt.mean().std()
# per-task difference of mean log tokens between two conditions that should not differ
# (tests present vs removed) gives the noise of a paired contrast, interaction included
lt = both.assign(lt=np.log(both.total_tokens)).groupby(["task", "level"]).lt.mean().unstack()
sd_diff = (lt.present - lt.removed).std()
print(f"  within-task SD {within:.2f}, between-task SD {between:.2f}, SD of per-task paired difference "
      f"(3 v 3 runs) {sd_diff:.2f}")
for n in (40, 71):
    se = sd_diff / np.sqrt(n)
    print(f"  {n} tasks: SE {se:.3f}; 80% power, Holm over 3 contrasts (alpha .0167): "
          f"{1 - np.exp(-3.23 * se):.0%} change in tokens")
