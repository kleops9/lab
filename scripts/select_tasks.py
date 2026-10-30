"""Select experiment tasks from SWE-bench Verified.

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
  uv run scripts/select_tasks.py --report       # eligibility table only
  uv run scripts/select_tasks.py                # write tasks/selected.jsonl, tasks/dataset.jsonl
"""

import argparse
import json
import random
import re
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

from datasets import load_dataset
from unidiff import PatchSet

ROOT = Path(__file__).resolve().parent.parent
DATASET = "SWE-bench/SWE-bench_Verified"
EASY = {"<15 min fix", "15 min - 1 hour"}
MIN_P2P = 5
MIN_P2P_REMOVED = 3

DJANGO_ID = re.compile(r"^\S+ \(([\w.]+)\)")


def as_list(v):
    return json.loads(v) if isinstance(v, str) else list(v)


def is_test_path(path):
    parts = path.split("/")
    return any(p in ("tests", "test", "testing") for p in parts) or parts[-1].startswith("test_")


def test_file_of(test_id, repo):
    """Map a SWE-bench test id to its file path, or None if the format has no path."""
    if "::" in test_id:
        return test_id.split("::", 1)[0]
    if repo == "django/django":
        m = DJANGO_ID.match(test_id)
        if m:
            module = m.group(1).rsplit(".", 1)[0]  # drop the TestCase class
            return "tests/" + module.replace(".", "/") + ".py"
    return None


def analyse(row):
    src = PatchSet(row["patch"])
    tests = PatchSet(row["test_patch"])
    f2p = as_list(row["FAIL_TO_PASS"])
    p2p = as_list(row["PASS_TO_PASS"])

    src_files = [f for f in src if not is_test_path(f.path)]
    removed = sorted(f.path for f in tests if f.is_modified_file)
    p2p_removed = [t for t in p2p if test_file_of(t, row["repo"]) in removed]

    reasons = []
    if row.get("difficulty") not in EASY:
        reasons.append("difficulty")
    if not 1 <= len(src_files) <= 2 or any(f.is_added_file or f.is_removed_file for f in src_files):
        reasons.append("src_files")
    if not removed:
        reasons.append("no_modified_test_file")
    if not f2p or len(p2p) < MIN_P2P:
        reasons.append("few_tests")
    if len(p2p_removed) < MIN_P2P_REMOVED:
        reasons.append("p2p_not_in_removed")

    return reasons, {
        "instance_id": row["instance_id"],
        "repo": row["repo"],
        "version": row["version"],
        "image": row["image"],
        "created_at": row["created_at"],
        "difficulty": row.get("difficulty"),
        "src_files": [f.path for f in src_files],
        "gold_lines_changed": sum(f.added + f.removed for f in src_files),
        "removed_test_files": removed,
        "n_f2p": len(f2p),
        "n_p2p": len(p2p),
        "n_p2p_in_removed": len(p2p_removed),
    }


def apportion(total, caps):
    """Split total as evenly as possible across keys, never exceeding caps[key]."""
    alloc = {k: 0 for k in caps}
    while total > 0:
        open_keys = [k for k in caps if alloc[k] < caps[k]]
        if not open_keys:
            raise SystemExit("not enough eligible tasks in the chosen repos")
        for k in sorted(open_keys, key=lambda k: alloc[k]):
            if total == 0:
                break
            alloc[k] += 1
            total -= 1
    return alloc


def proportional(total, weights):
    """Largest-remainder apportionment of total in proportion to weights."""
    s = sum(weights.values())
    raw = {k: total * w / s for k, w in weights.items()}
    alloc = {k: int(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: raw[k] - alloc[k], reverse=True)[: total - sum(alloc.values())]:
        alloc[k] += 1
    return alloc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true", help="print eligibility only, write nothing")
    args = ap.parse_args()

    cfg = tomllib.loads((ROOT / "config.toml").read_text())["design"]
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

    out = ROOT / "tasks"
    out.mkdir(exist_ok=True)
    with (out / "selected.jsonl").open("w") as f:
        for t in selected:
            f.write(json.dumps(t) + "\n")
    # frozen copy of the full dataset rows, used for grading (contains gold patches)
    ids = {t["instance_id"] for t in selected}
    with (out / "dataset.jsonl").open("w") as f:
        for row in rows:
            if row["instance_id"] in ids:
                f.write(json.dumps(dict(row)) + "\n")

    print("\nselected (repo version: pilot + main, of which tests-present):")
    for repo in sorted(alloc):
        print(f"  {repo} {versions[repo]}: {pilot_alloc[repo]} + {main_alloc[repo]}, {present_alloc[repo]} present"
              f"  (eligible {caps[repo]})")
    print("wrote tasks/selected.jsonl and tasks/dataset.jsonl")


if __name__ == "__main__":
    main()
