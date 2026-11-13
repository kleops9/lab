"""Broader hidden regression suite.

SWE-bench's PASS_TO_PASS only covers the test files in the task's reference test patch, so a
change that breaks the module elsewhere goes unseen (the pilot had 0 regressions in 40 runs).
This module runs a wider, fixed suite per repository against the original tests:

  baseline (once per task, cached in tasks/<set>/baselines/):
      original code twice + gold patch once; "stable" = tests that pass in all three,
      so flaky tests and tests the real fix intentionally changes are excluded.
  per run:
      agent patch once; any stable test that does not pass is re-run once with the whole
      suite (Django: in reverse order). Tests failing both times are checked against the
      original code, run again now: a test that fails there too broke because of the date or
      the environment, not the patch, and does not count. The rest are regressions.

Suites run with a UTF-8 locale. The images leave LANG unset, so Python falls back to ASCII; Django
3.0 then crashes rendering its debug page (technical_500.html has UTF-8 characters) whenever an
earlier test in the same worker leaked DEBUG=True. Which tests share a worker varies between runs,
so this showed up as random failures, twice in a row in one pilot run. The reverse-order rerun
keeps other test-order effects from repeating.

The base control exists because some tests depend on the current date: Django's test_time02
compares against now() in America/Chicago and started failing on base code when US daylight
saving ended (2026-11-01), after the baselines were built.

A suite that hits the time limit is run once more before its result counts (see run_suite).

Only one suite runs at a time on the machine (a file lock), whichever process starts it: suites
running side by side slowed each other past the time limit and made timing-sensitive tests fail.
"""

import fcntl

import hashlib
import json
import re
import subprocess

from swebench.harness.constants import TestStatus
from swebench.harness.log_parsers import PARSER_REGISTRY

from common import RUNS, TASKS, WORK, load_dataset_rows, sh

# Bump when the suite environment changes; baselines from another version are not comparable.
# v1: ASCII locale, same-order rerun (simple set, complex probe). v2: UTF-8, reverse-order rerun.
BASELINE_VERSION = 2
BASELINES = TASKS / "baselines" / f"v{BASELINE_VERSION}"
# Bump when grading changes (regrade with grade.py --regrade-ext --force). v3: base control.
SUITE_VERSION = 3
SUITE_LOCK = WORK / "suite.lock"
SUITE_ENV = ["-e", "LANG=C.UTF-8", "-e", "LC_ALL=C.UTF-8"]
# The images' setuptools vendors typeguard, whose pytest11 entry point breaks the in-process
# pytest runs of pytest's own suite (old addini rejects type="string"): 1,286 false failures on 5787.
REPO_ENV = {"pytest-dev/pytest": ["-e", "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1"]}
RERUN_FLAGS = {"django/django": "--reverse"}
SUITE_TIMEOUT_S = 30 * 60
PASSED = TestStatus.PASSED.value

# Fixed per repository before the main run (see prereg). {targets} is filled per task.
SUITES = {
    "django/django": "./tests/runtests.py --verbosity 2 --settings=test_sqlite --parallel 4 {targets}",
    "pydata/xarray": "pytest -rA -p no:cacheprovider {targets}",
    "scikit-learn/scikit-learn": "pytest -rA -p no:cacheprovider {targets}",
    # env, because run_suite puts `timeout` in front of the command. A few sympy tests take 10+
    # minutes (sympy-17630: test_pinv 729s, test_eigen 539s); --timeout=60 reports them as not
    # passing, so a test that is that slow on the original code is left out of the stable set.
    "sympy/sympy": "env PYTHONWARNINGS='ignore::UserWarning,ignore::SyntaxWarning' "
                   "bin/test -C --verbose --timeout=60 {targets}",
    # the rest use SWE-bench's own test command (sphinx's tox env only wraps pytest) and its log
    # parser; pytest's own suite keeps the cache plugin, which its tests exercise. A test module
    # that fails to import (old astropy uses np.int, gone from the image's numpy) would otherwise
    # abort the whole run; with --continue-on-collection-errors it just has no stable tests.
    "astropy/astropy": "pytest -rA -p no:cacheprovider --continue-on-collection-errors {targets}",
    "sphinx-doc/sphinx": "pytest -rA -p no:cacheprovider --continue-on-collection-errors {targets}",
    "pytest-dev/pytest": "pytest -rA --continue-on-collection-errors {targets}",
    "pylint-dev/pylint": "pytest -rA -p no:cacheprovider --continue-on-collection-errors {targets}",
    "mwaskom/seaborn": "pytest --no-header -rA -p no:cacheprovider --continue-on-collection-errors {targets}",
}
WHOLE_SUITE = {"sphinx-doc/sphinx": "tests", "pytest-dev/pytest": "testing", "pylint-dev/pylint": "tests",
               "mwaskom/seaborn": "tests"}

SYMPY_FILE = re.compile(r"^(sympy/\S+\.py)\[\d+\]")
SYMPY_TEST = re.compile(r"^(test_\w+) (\S+)")


def parse_sympy(log):
    """bin/test --verbose prints a header per test file, then one line per test. SWE-bench's sympy
    parser keys tests by bare name, which merges same-named tests from different files and misses
    the last test of each file (its line ends in [OK]/[FAIL]); this one keys by file::name and stops
    at the summary sections, whose "test_x - Took 60s" lines are not results."""
    out, current = {}, None
    for line in log.splitlines():
        if line.startswith(("____", "====")):  # section rules: failure details, the slowest-tests list
            current = None
            continue
        m = SYMPY_FILE.match(line)
        if m:
            current = m.group(1)
            continue
        m = SYMPY_TEST.match(line)
        if m and current:
            out[f"{current}::{m.group(1)}"] = PASSED if m.group(2) == "ok" else TestStatus.FAILED.value
    return out


# repos whose broader-suite output needs a parser other than the task's SWE-bench one
PARSERS = {"sympy/sympy": parse_sympy}


XARRAY_CORE = [f"xarray/tests/test_{m}.py" for m in (
    "dataset", "dataarray", "variable", "merge", "combine", "concat", "computation", "indexing", "groupby")]


def targets(task):
    """What the suite covers for this task."""
    repo = task["repo"]
    if repo == "django/django":
        return ""  # the whole Django test suite
    if repo in WHOLE_SUITE:
        return WHOLE_SUITE[repo]
    if repo == "astropy/astropy":
        # like sympy: the subpackage of every changed source file (astropy/io one level further),
        # plus removed test files outside those subpackages; the whole astropy suite is too slow
        pkgs = set()
        for f in task["src_files"]:
            parts = f.split("/")
            if parts[0] == "astropy" and len(parts) > 2:
                depth = 3 if parts[1] == "io" and len(parts) > 3 else 2
                pkgs.add("/".join(parts[:depth]))
        files = {f for f in task["removed_test_files"] if not any(f.startswith(p + "/") for p in pkgs)}
        return " ".join(sorted(pkgs | files))
    if repo == "pydata/xarray":
        # the full xarray suite takes ~8 min; the core files take ~1 min and cover the data model
        files = set(XARRAY_CORE) | {f for f in task["removed_test_files"] if f.startswith("xarray/tests/")}
        return " ".join(sorted(files))
    if repo == "sympy/sympy":
        # the top-level subpackage of every changed source file (sympy/physics is split one level
        # further: its subpackages are large and independent), plus each removed test file that
        # lies outside those subpackages
        pkgs = set()
        for f in task["src_files"]:
            parts = f.split("/")
            if parts[0] == "sympy" and len(parts) > 2:
                depth = 3 if parts[1] == "physics" and len(parts) > 3 else 2
                pkgs.add("/".join(parts[:depth]))
        files = {f for f in task["removed_test_files"] if not any(f.startswith(p + "/") for p in pkgs)}
        return " ".join(sorted(pkgs | files))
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


def run_suite(task, patch, label, rerun=False):
    """Run the suite in a fresh, network-less container from the task image. Returns
    ({test: status}, log, timed_out).

    The time limit runs inside the container (timeout signals the suite's whole process group);
    snap confinement blocks signals from a host-side timeout to the docker client. If that ever
    fails, the container is removed from outside, which ends the exec."""
    SUITE_LOCK.parent.mkdir(parents=True, exist_ok=True)
    # A suite that hits the time limit runs once more: the suites of django-12155 and 13195
    # hang now and then on the original code (about half of their runs), and a hang leaves the
    # later tests unrun. A patch that really hangs the suite hangs it both times.
    earlier = ""
    for attempt in (1, 2):
        with SUITE_LOCK.open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # released when the file closes
            results, log, timed_out = _run_suite(task, patch, f"{label}:try{attempt}", rerun)
        if not timed_out:
            break
        earlier += log[-20_000:] + "\n\n==== timed out; running the suite again ====\n\n"
    return results, earlier + log, timed_out


def _run_suite(task, patch, label, rerun):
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
        if rerun and task["repo"] in RERUN_FLAGS:
            cmd += " " + RERUN_FLAGS[task["repo"]]
        p = subprocess.Popen(["docker", "exec", *SUITE_ENV, *REPO_ENV.get(task["repo"], []), "-w", "/testbed", name, "bash", "-c",
                              f"source /opt/miniconda3/bin/activate testbed && "
                              f"timeout -k 30 {SUITE_TIMEOUT_S} {cmd}"],
                             text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            out, err = p.communicate(timeout=SUITE_TIMEOUT_S + 120)
        except subprocess.TimeoutExpired:
            sh("docker", "rm", "-f", name, check=False)
            out, err = p.communicate()
        timed_out = p.returncode in (124, 137) or p.returncode < 0
        log = out + err + (f"\n\n==== suite timed out after {SUITE_TIMEOUT_S}s ====\n" if timed_out else "")
        parser = PARSERS.get(task["repo"]) or (
            lambda log: PARSER_REGISTRY[load_dataset_rows()[task["instance_id"]]["log_parser"]](log, None))
        return parser(log), log, timed_out
    finally:
        sh("docker", "rm", "-f", name, check=False)


def baseline(task):
    path = BASELINES / f"{task['instance_id']}.json"
    if path.exists():
        return json.loads(path.read_text())
    gold = load_dataset_rows()[task["instance_id"]]["patch"]
    runs = {}
    for label, patch in (("base1", ""), ("base2", ""), ("gold", gold)):
        runs[label], log, timed_out = run_suite(task, patch, label)
        if timed_out:
            raise RuntimeError(f"{label} suite timed out for {task['instance_id']}; last output:\n"
                               + log[-1500:])
    base1, base2, golds = runs["base1"], runs["base2"], runs["gold"]
    stable = sorted(t for t, s in base1.items() if s == PASSED and base2.get(t) == PASSED
                    and golds.get(t) == PASSED)
    out = {"instance_id": task["instance_id"], "suite_version": BASELINE_VERSION, "targets": targets(task),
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
        return {"ext_status": "empty_patch", "ext_regression": False, "ext_failed": [], "ext_n_stable": b["n_stable"],
                "ext_suite_version": SUITE_VERSION}
    try:
        first, log, timed_out = run_suite(task, patch, f"{rid}:1")
    except RuntimeError as e:
        return {"ext_status": "error", "ext_error": str(e)}
    failing = [t for t in b["stable"] if first.get(t) != PASSED]
    confirmed, flaky = failing, []
    if failing:
        second, log2, timed_out2 = run_suite(task, patch, f"{rid}:2", rerun=True)
        timed_out = timed_out or timed_out2
        confirmed = [t for t in failing if second.get(t) != PASSED]
        flaky = sorted(set(failing) - set(confirmed))
        log += "\n\n==== rerun ====\n" + log2
    env_failed = []
    if confirmed:
        base, log3, _ = run_suite(task, "", f"{rid}:base")
        env_failed = [t for t in confirmed if base.get(t) != PASSED]
        confirmed = [t for t in confirmed if base.get(t) == PASSED]
        log += "\n\n==== original code ====\n" + log3
    (RUNS / rid / "regression_suite.log").write_text(log[-2_000_000:])
    # a suite that hangs on the agent's patch leaves later stable tests unrun, so they count as
    # failing; ext_timed_out marks such runs for the analysis
    return {"ext_status": "graded", "ext_regression": bool(confirmed), "ext_failed": confirmed,
            "ext_n_failed": len(confirmed), "ext_flaky": flaky, "ext_env_failed": env_failed,
            "ext_n_stable": b["n_stable"],
            "ext_timed_out": timed_out, "ext_suite_version": SUITE_VERSION}
