"""Select the complex task set from SWE-bench Verified.

The simple set (select_simple_tasks.py) gave no regressions in 40 pilot runs: its fixes are
too small for plain coding to break anything (results/pilot_findings.md). This set keeps the
larger changes, where a coding agent plausibly breaks existing behaviour.

A task is eligible when:
  - its repo is in sets.complex.repos (Django and sympy, every version; each repo has a fixed
    broader regression suite in regress.py),
  - it is rated "1-4 hours" or ">4 hours", or it is rated "15 min - 1 hour" and its gold patch
    changes at least min_gold_lines source lines or touches at least min_src_files source files,
  - the gold patch changes at least one source file (new and deleted files are allowed),
  - the same test conditions as the simple set hold (an existing test file to remove, enough
    hidden pass-to-pass tests in it),
  - it is not in the simple set, so the two sets are disjoint.

Every eligible task is used. pilot_tasks of them, drawn from pilot_repos (Django) and
stratified by kind (rated 1 hour+ or large patch), form the probe and are held out of main;
sympy was added after the probe ran, so the probe draw is restricted to Django to keep it
unchanged. present_share of main also runs at the tests-present level. Each (repo, version)
needs its own environment image.

Usage:
  uv run scripts/select_complex_tasks.py --report   # eligibility table only
  uv run scripts/select_complex_tasks.py            # write tasks/complex/selected.jsonl, dataset.jsonl
"""

import argparse
import json
import random
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

from datasets import load_dataset

from tasksel import DATASET, describe, proportional, test_reasons, write_set

ROOT = Path(__file__).resolve().parent.parent
HARD = {"1-4 hours", ">4 hours"}
MEDIUM = "15 min - 1 hour"


def kind(info, cfg):
    """'hard' (rated 1 hour+), 'large' (big medium-rated patch), or None (not complex)."""
    if info["difficulty"] in HARD:
        return "hard"
    if info["difficulty"] == MEDIUM and (info["gold_lines_changed"] >= cfg["min_gold_lines"]
                                         or len(info["src_files"]) >= cfg["min_src_files"]):
        return "large"
    return None


def analyse(row, cfg, simple_ids):
    _, info = describe(row, unpathed_ids_in_test_patch=True)
    info["kind"] = kind(info, cfg)
    reasons = []
    if row["repo"] not in cfg["repos"]:
        reasons.append("repo")
    if info["kind"] is None:
        reasons.append("not_complex")
    if not info["src_files"]:
        reasons.append("no_src_files")
    if row["instance_id"] in simple_ids:
        reasons.append("in_simple_set")
    return reasons + test_reasons(info), info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true", help="print eligibility only, write nothing")
    args = ap.parse_args()

    full = tomllib.loads((ROOT / "config.toml").read_text())
    cfg = {**full["design"], **full["sets"]["complex"]}
    simple = ROOT / "tasks" / "simple" / "selected.jsonl"
    simple_ids = {json.loads(l)["instance_id"] for l in simple.read_text().splitlines()}
    rows = load_dataset(DATASET, split="test")

    eligible, rejected = [], Counter()
    for row in rows:
        if row["repo"] not in cfg["repos"]:
            continue
        reasons, info = analyse(row, cfg, simple_ids)
        if reasons:
            rejected.update(reasons)
        else:
            eligible.append(info)

    print(f"{len(eligible)} eligible in {cfg['repos']}")
    print("rejection reasons (a task can have several):", dict(rejected))
    print("\neligible per repo and version (hard / large):")
    by_version = defaultdict(Counter)
    for t in eligible:
        by_version[(t["repo"], t["version"])][t["kind"]] += 1
    for r, v in sorted(by_version, key=lambda k: (k[0], [int(x) for x in k[1].split(".")])):
        print(f"  {r:14} {v:5} {by_version[(r, v)]['hard']:3d} / {by_version[(r, v)]['large']:3d}")
    lines = sorted(t["gold_lines_changed"] for t in eligible)
    print(f"gold lines changed: median {lines[len(lines) // 2]}, range {lines[0]}-{lines[-1]}; "
          f"multi-file: {sum(len(t['src_files']) > 1 for t in eligible)}")
    if args.report:
        return

    rng = random.Random(cfg["seed"])
    by_kind = defaultdict(list)
    for t in sorted(eligible, key=lambda t: t["instance_id"]):
        if t["repo"] in cfg["pilot_repos"]:
            by_kind[t["kind"]].append(t)
    pilot_alloc = proportional(cfg["pilot_tasks"], {k: len(v) for k, v in by_kind.items()})
    pilot_ids = {t["instance_id"] for k, v in by_kind.items() for t in rng.sample(v, pilot_alloc[k])}
    main_ = [t for t in sorted(eligible, key=lambda t: t["instance_id"]) if t["instance_id"] not in pilot_ids]
    present = {t["instance_id"] for t in rng.sample(main_, round(cfg["present_share"] * len(main_)))}

    selected = []
    for t in eligible:
        if t["instance_id"] in pilot_ids:
            selected.append({**t, "split": "pilot", "levels": ["removed"]})
        else:
            levels = ["removed", "present"] if t["instance_id"] in present else ["removed"]
            selected.append({**t, "split": "main", "levels": levels})
    selected.sort(key=lambda t: (t["split"] != "pilot", t["repo"], [int(x) for x in t["version"].split(".")],
                                 t["instance_id"]))
    write_set(ROOT / "tasks" / "complex", selected, rows)

    print(f"\nselected: {len(pilot_ids)} pilot (probe) + {len(main_)} main, {len(present)} of main also present")
    print("pilot:", *sorted(f"{t['instance_id']} ({t['version']}, {t['kind']}, {t['gold_lines_changed']} lines)"
                            for t in selected if t["split"] == "pilot"), sep="\n  ")
    print("wrote tasks/complex/selected.jsonl and tasks/complex/dataset.jsonl")


if __name__ == "__main__":
    main()
