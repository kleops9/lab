"""Helpers shared by the task-selection scripts (select_simple_tasks.py, select_complex_tasks.py)."""

import json
import re

from unidiff import PatchSet

DATASET = "SWE-bench/SWE-bench_Verified"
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


def describe(row, unpathed_ids_in_test_patch=False):
    """Facts about one SWE-bench row that the eligibility rules use, plus the task record.

    Some repos (sympy) give hidden test ids without a file path. SWE-bench only runs the files in
    the test patch, so with unpathed_ids_in_test_patch, a task whose test patch only modifies
    existing files counts all its pass-to-pass tests as living in the removed files. The simple
    set leaves this off so its selection stays as it was."""
    src = PatchSet(row["patch"])
    tests = PatchSet(row["test_patch"])
    f2p = as_list(row["FAIL_TO_PASS"])
    p2p = as_list(row["PASS_TO_PASS"])

    src_files = [f for f in src if not is_test_path(f.path)]
    removed = sorted(f.path for f in tests if f.is_modified_file)
    p2p_removed = [t for t in p2p if test_file_of(t, row["repo"]) in removed]
    if (unpathed_ids_in_test_patch and p2p and all(test_file_of(t, row["repo"]) is None for t in p2p)
            and all(f.is_modified_file for f in tests)):
        p2p_removed = p2p

    facts = {
        "adds_or_deletes_src": any(f.is_added_file or f.is_removed_file for f in src_files),
    }
    info = {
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
    return facts, info


def test_reasons(info):
    """Rejection reasons that apply to every task set: the tests-removed level and regression
    measurement both need hidden pass-to-pass tests in test files the agent can be denied."""
    reasons = []
    if not info["removed_test_files"]:
        reasons.append("no_modified_test_file")
    if not info["n_f2p"] or info["n_p2p"] < MIN_P2P:
        reasons.append("few_tests")
    if info["n_p2p_in_removed"] < MIN_P2P_REMOVED:
        reasons.append("p2p_not_in_removed")
    return reasons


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


def write_set(out, selected, rows):
    """Write <out>/selected.jsonl and <out>/dataset.jsonl (frozen rows with gold patches, used
    for grading)."""
    out.mkdir(parents=True, exist_ok=True)
    with (out / "selected.jsonl").open("w") as f:
        for t in selected:
            f.write(json.dumps(t) + "\n")
    ids = {t["instance_id"] for t in selected}
    with (out / "dataset.jsonl").open("w") as f:
        for row in rows:
            if row["instance_id"] in ids:
                f.write(json.dumps(dict(row)) + "\n")
