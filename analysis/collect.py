"""One row per main run, from the run folders, for the analysis. Usage (from the repo root):
  TASK_SET=complex .venv/bin/python analysis/collect.py      # writes results/runs.csv, results/reruns.csv
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
from unidiff import PatchSet

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from common import RUNS, plan, read_json  # noqa: E402

OUT = ROOT / "results"
CONDITIONS = {"A": "A", "A_prime": "A′", "B": "B", "C": "C"}


def replies(transcript):
    """Model replies (what Claude Code's --max-turns counts): distinct assistant message ids,
    leaving out Claude Code's synthetic error messages."""
    ids = set()
    for line in transcript.open():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        m = e.get("message") if isinstance(e, dict) and e.get("type") == "assistant" else None
        if isinstance(m, dict) and m.get("model") != "<synthetic>":
            ids.add(m.get("id"))
    return len(ids)


def patch_size(diff_text):
    if not diff_text.strip():
        return 0, 0, 0
    ps = PatchSet(diff_text)
    return len(ps), sum(f.added for f in ps), sum(f.removed for f in ps)


ANSI = re.compile(r"\x1b\[[0-9;]*m")
SUMMARY = re.compile(r"^Ran \d+ tests? in|^=+ .*\bin [\d.]+s.*=+\s*$|tests finished:", re.M)


def suite_incomplete(log_path):
    """True if the last suite pass with the patch (the rerun, which confirms each failure) did not reach
    its runner's final summary line, so tests after the crash went unreported and count as failing.
    7 runs, all Django, where the parallel runner died pickling a test error with the patch
    (django-11087 C r1, django-11885 x6). A test did error, so the regression outcome stands; the
    count is unreliable. Logs keep their last 2 MB, so for long Django logs the first pass is cut off;
    the rerun is the section just before "original code"."""
    parts = re.split(r"\n\n==== (rerun|original code) ====\n", ANSI.sub("", log_path.read_text(errors="replace")))
    names = ["first"] + parts[1::2]
    texts = parts[0::2]
    patch_passes = [t for n, t in zip(names, texts) if n != "original code"]
    return not SUMMARY.search(patch_passes[-1])


def row(r):
    d = RUNS / r["id"]
    m, g = read_json(d / "meta.json"), read_json(d / "grade.json")
    phases = m.get("phases", [])
    files, added, removed = patch_size((d / "patch_graded.diff").read_text())
    usage = m.get("usage") or {}
    return {
        "run": r["id"], "task": m["instance_id"], "repo": m["repo"], "level": m["level"],
        "condition": CONDITIONS[m["condition"]], "rep": m["rep"],
        # outcomes
        "resolved": bool(g.get("resolved")),
        "regression": bool(g["ext_regression"]),           # primary: broader suite
        "suite_incomplete": (incomplete := suite_incomplete(d / "regression_suite.log")),
        "n_regressed": None if incomplete else g.get("ext_n_failed", 0),
        "n_env_failed": len(g.get("ext_env_failed") or []),
        "n_stable": g.get("ext_n_stable"),
        "swe_status": g["status"],
        "p2p_regression": g.get("regression"),              # secondary: SWE-bench PASS_TO_PASS (None if tests crashed)
        # effort
        "turns": m.get("num_turns"),                        # Claude Code's num_turns (tool round trips)
        "replies": replies(d / "transcript.jsonl"),         # model replies (the unit --max-turns enforces)
        "input_tokens": usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
                        + usage.get("cache_read_input_tokens", 0),
        "output_tokens": usage.get("output_tokens", 0),
        "notional_cost_usd": m.get("notional_cost_usd"),
        "wall_s": m.get("wall_s"),
        "hit_turn_limit": any(p.get("subtype") == "error_max_turns" for p in phases)
                          or m.get("subtype") == "error_max_turns",
        # protocol fidelity (B, C)
        "gate_pass_first": m.get("gate_pass_first"),
        "gate_pass_after_retry": m.get("gate_pass_after_retry"),
        "char_pass_base": m.get("char_pass_base"),
        "char_pass_final": m.get("char_pass_final"),
        "n_phase1_reverted": len(m.get("phase1_reverted") or []) if m["condition"] in ("B", "C") else None,
        # change size (graded source patch)
        "files_touched": files, "lines_added": added, "lines_removed": removed,
        "empty_patch": files == 0,
    }


def reruns():
    """Attempts per run that did not finish (crash, usage limit, environment error), from the main log."""
    attempts, rid = Counter(), None
    for line in (ROOT / "logs" / "main.log").read_text().splitlines():
        if m := re.match(r"\[\d\d:\d\d\] (\S+)$", line):
            rid = m.group(1)
        elif rid and (m := re.match(r"  (crashed|limited|env_error)\b", line)):
            attempts[(rid, m.group(1))] += 1
    return pd.DataFrame([{"run": k[0], "reason": k[1], "attempts": v} for k, v in attempts.items()])


def main():
    runs = plan("main")
    missing = [r["id"] for r in runs if (read_json(RUNS / r["id"] / "meta.json") or {}).get("status") != "done"]
    if missing:
        raise SystemExit(f"{len(missing)} runs not done, e.g. {missing[:3]}")
    OUT.mkdir(exist_ok=True)
    df = pd.DataFrame([row(r) for r in runs])
    df.to_csv(OUT / "runs.csv", index=False)
    rr = reruns()
    rr = rr[rr.run.isin(df.run)]
    rr.to_csv(OUT / "reruns.csv", index=False)
    print(f"{len(df)} runs -> {OUT / 'runs.csv'}; {rr.attempts.sum()} unfinished attempts -> {OUT / 'reruns.csv'}")


if __name__ == "__main__":
    main()
