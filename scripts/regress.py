"""Broader hidden regression suite.

SWE-bench's PASS_TO_PASS only covers the test files in the task's reference test patch, so a
change that breaks the module elsewhere goes unseen (the pilot had 0 regressions in 40 runs).
This module runs a wider, fixed suite per repository against the original tests:

  baseline (once per task, cached in tasks/baselines/):
      original code twice + gold patch once; "stable" = tests that pass in all three,
      so flaky tests and tests the real fix intentionally changes are excluded.
  per run:
      agent patch once; any stable test that does not pass is re-run once with the whole
      suite, and only tests failing both times count as regressions.
"""

import hashlib
import json
import subprocess

from swebench.harness.constants import TestStatus
from swebench.harness.log_parsers import PARSER_REGISTRY

from common import ROOT, RUNS, load_dataset_rows, sh

BASELINES = ROOT / "tasks" / "baselines"
SUITE_TIMEOUT_S = 30 * 60
PASSED = TestStatus.PASSED.value

# Fixed per repository before the main run (see prereg). {targets} is filled per task.
SUITES = {
    "django/django": "./tests/runtests.py --verbosity 2 --settings=test_sqlite --parallel 4 {targets}",
    "pydata/xarray": "pytest -rA -p no:cacheprovider {targets}",
    "scikit-learn/scikit-learn": "pytest -rA -p no:cacheprovider {targets}",
}


XARRAY_CORE = [f"xarray/tests/test_{m}.py" for m in (
    "dataset", "dataarray", "variable", "merge", "combine", "concat", "computation", "indexing", "groupby")]


def targets(task):
    """What the suite covers for this task."""
    repo = task["repo"]
    if repo == "django/django":
        return ""  # the whole Django test suite
    if repo == "pydata/xarray":
        # the full xarray suite takes ~8 min; the core files take ~1 min and cover the data model
        files = set(XARRAY_CORE) | {f for f in task["removed_test_files"] if f.startswith("xarray/tests/")}
        return " ".join(sorted(files))
    # scikit-learn: every subpackage the gold patch or the removed tests touch, with all test
    # directories below it (the full sklearn suite is too slow to run per agent run). Top-level
    # modules (sklearn/x.py) use their own test files, not all of sklearn/tests (test_common is slow).
    out = set()
    for f in task["src_files"] + task["removed_test_files"]:
        parts = f.split("/")
        if parts[0] != "sklearn":
            continue
        if len(parts) > 2 and parts[1] != "tests":
            out.add("/".join(parts[:2]))
        elif parts[1] == "tests":
            out.add(f)
        else:
            stem = parts[1].removesuffix(".py")
            out.add(f"sklearn/tests/test_{stem}.py")
    return " ".join(sorted(out))


def run_suite(task, patch, label):
    """Run the suite in a fresh, network-less container from the task image. Returns
    ({test: status}, log)."""
    name = "cht-reg-" + hashlib.sha1(f"{task['instance_id']}:{label}".encode()).hexdigest()[:12]
    sh("docker", "rm", "-f", name, check=False)
    sh("docker", "run", "-d", "--name", name, "--network", "none", task["image"], "sleep", "infinity")
    try:
        if patch.strip():
            p = subprocess.run(["docker", "exec", "-i", name, "git", "-C", "/testbed", "apply", "-"],
                               input=patch, text=True, capture_output=True)
            if p.returncode != 0:
                raise RuntimeError(f"patch does not apply: {p.stderr[-500:]}")
        cmd = SUITES[task["repo"]].format(targets=targets(task))
        p = subprocess.run(["timeout", str(SUITE_TIMEOUT_S), "docker", "exec", "-w", "/testbed", name, "bash", "-c",
                            f"source /opt/miniconda3/bin/activate testbed && {cmd}"],
                           text=True, capture_output=True)
        log = p.stdout + p.stderr
        rows = load_dataset_rows()
        return PARSER_REGISTRY[rows[task["instance_id"]]["log_parser"]](log, None), log
    finally:
        sh("docker", "rm", "-f", name, check=False)


def baseline(task):
    path = BASELINES / f"{task['instance_id']}.json"
    if path.exists():
        return json.loads(path.read_text())
    gold = load_dataset_rows()[task["instance_id"]]["patch"]
    base1, _ = run_suite(task, "", "base1")
    base2, _ = run_suite(task, "", "base2")
    golds, _ = run_suite(task, gold, "gold")
    stable = sorted(t for t, s in base1.items() if s == PASSED and base2.get(t) == PASSED
                    and golds.get(t) == PASSED)
    out = {"instance_id": task["instance_id"], "targets": targets(task),
           "n_tests_base": len(base1), "n_stable": len(stable),
           "flaky": sorted(t for t in base1 if (base1[t] == PASSED) != (base2.get(t) == PASSED)),
           "changed_by_gold": sorted(t for t, s in base1.items() if s == PASSED and base2.get(t) == PASSED
                                     and golds.get(t) != PASSED),
           "stable": stable}
    if not stable:
        raise RuntimeError(f"no stable tests for {task['instance_id']}; check the suite command")
    BASELINES.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1))
    return out


def regressions(task, patch, rid):
    """Extended-regression outcome for one agent patch."""
    b = baseline(task)
    if not patch.strip():
        return {"ext_status": "empty_patch", "ext_regression": False, "ext_failed": [], "ext_n_stable": b["n_stable"]}
    try:
        first, log = run_suite(task, patch, f"{rid}:1")
    except RuntimeError as e:
        return {"ext_status": "error", "ext_error": str(e)}
    failing = [t for t in b["stable"] if first.get(t) != PASSED]
    confirmed, flaky = failing, []
    if failing:
        second, log2 = run_suite(task, patch, f"{rid}:2")
        confirmed = [t for t in failing if second.get(t) != PASSED]
        flaky = sorted(set(failing) - set(confirmed))
        log += "\n\n==== rerun ====\n" + log2
    (RUNS / rid / "regression_suite.log").write_text(log[-2_000_000:])
    return {"ext_status": "graded", "ext_regression": bool(confirmed), "ext_failed": confirmed,
            "ext_n_failed": len(confirmed), "ext_flaky": flaky, "ext_n_stable": b["n_stable"]}
