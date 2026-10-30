"""Select the simple task set from SWE-bench Verified (pilots 1 and 2 ran on it).

A task is eligible when:
  - its difficulty is under one hour (keeps Claude Pro usage per run low),
  - the gold patch modifies 1-2 existing source files (no new or deleted files),
  - the test patch modifies at least one existing test file. These become the
    "removed" tests in the tests-removed level. SWE-bench's evaluation only runs
    the test files in the test patch, so the hidden PASS_TO_PASS tests are the
    touched module's own tests,
  - at least MIN_P2P_REMOVED hidden pass-to-pass tests live in those files, so a
    regression in the touched module is actually measurable.

Selection takes the largest version of each of the top max_repos repos: each
(repo, version) needs its own Docker environment image, disk is the limit, and
more than one repo is needed for the results to mean anything beyond that repo.

Usage:
  uv run scripts/select_simple_tasks.py --report   # eligibility table only
  uv run scripts/select_simple_tasks.py            # write tasks/simple/selected.jsonl, dataset.jsonl
"""

import argparse
import random
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

from datasets import load_dataset

from tasksel import DATASET, apportion, describe, proportional, test_reasons, write_set

ROOT = Path(__file__).resolve().parent.parent
EASY = {"<15 min fix", "15 min - 1 hour"}


def analyse(row):
    facts, info = describe(row)
    reasons = []
    if info["difficulty"] not in EASY:
        reasons.append("difficulty")
    if not 1 <= len(info["src_files"]) <= 2 or facts["adds_or_deletes_src"]:
        reasons.append("src_files")
    return reasons + test_reasons(info), info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true", help="print eligibility only, write nothing")
    args = ap.parse_args()

    full = tomllib.loads((ROOT / "config.toml").read_text())
    cfg = {**full["design"], **full["sets"]["simple"]}
    rows = load_dataset(DATASET, split="test")

    eligible, rejected = [], Counter()
    for row in rows:
        reasons, info = analyse(row)
        if reasons:
            rejected.update(reasons)
        else:
            eligible.append(info)

    groups = Counter((t["repo"], t["version"]) for t in eligible)
    print(f"{len(rows)} tasks, {len(eligible)} eligible")
    print("rejection reasons (a task can have several):", dict(rejected))
    print("\neligible per (repo, version):")
    for (repo, version), n in groups.most_common(25):
        print(f"  {n:4d}  {repo} {version}")
    if args.report:
        return

    # largest version per repo, then the top repos by that size
    best = {}
    for (repo, version), n in groups.most_common():
        if repo not in best and repo not in cfg["exclude_repos"]:
            best[repo] = (version, n)
    chosen = sorted(best.items(), key=lambda kv: -kv[1][1])[: cfg["max_repos"]]
    caps = {repo: n for repo, (version, n) in chosen}
    versions = {repo: version for repo, (version, n) in chosen}

    need = cfg["main_tasks"] + cfg["pilot_tasks"]
    alloc = apportion(need, caps)
    pilot_alloc = proportional(cfg["pilot_tasks"], alloc)
    main_alloc = {r: alloc[r] - pilot_alloc[r] for r in alloc}
    present_alloc = proportional(cfg["present_tasks"], main_alloc)

    rng = random.Random(cfg["seed"])
    by_repo = defaultdict(list)
    for t in eligible:
        if versions.get(t["repo"]) == t["version"]:
            by_repo[t["repo"]].append(t)

    selected = []
    for repo in sorted(alloc):
        pool = sorted(by_repo[repo], key=lambda t: t["instance_id"])
        picked = rng.sample(pool, alloc[repo])
        pilot, main_ = picked[: pilot_alloc[repo]], picked[pilot_alloc[repo] :]
        present = {t["instance_id"] for t in rng.sample(main_, present_alloc[repo])}
        for t in pilot:
            selected.append({**t, "split": "pilot", "levels": ["removed"]})
        for t in main_:
            levels = ["removed", "present"] if t["instance_id"] in present else ["removed"]
            selected.append({**t, "split": "main", "levels": levels})
    selected.sort(key=lambda t: (t["split"] != "pilot", t["repo"], t["instance_id"]))

    write_set(ROOT / "tasks" / "simple", selected, rows)

    print("\nselected (repo version: pilot + main, of which tests-present):")
    for repo in sorted(alloc):
        print(f"  {repo} {versions[repo]}: {pilot_alloc[repo]} + {main_alloc[repo]}, {present_alloc[repo]} present"
              f"  (eligible {caps[repo]})")
    print("wrote tasks/simple/selected.jsonl and tasks/simple/dataset.jsonl")


if __name__ == "__main__":
    main()
