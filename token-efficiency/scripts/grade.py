"""Grade agent patches with the SWE-bench harness (hidden FAIL_TO_PASS / PASS_TO_PASS tests).

Usage:
  uv run scripts/grade.py --gold [--split pilot]   # check environments: gold patch must resolve
  uv run scripts/grade.py                          # grade every finished, ungraded run
"""

import argparse
import fnmatch
import json
import sys
import time

from common import ROOT, RUNS, TASKS, ensure_image, load_tasks, read_json, remove_image, sh
from regress import SUITE_VERSION, baseline, regressions

DATASET = TASKS / "dataset.jsonl"
EVAL_LOGS = ROOT / "logs" / "run_evaluation"


def evaluate(instance_id, eval_id, patch):
    """Run the harness for one patch. Returns the report dict, or None on harness error."""
    preds = RUNS / eval_id / "prediction.jsonl"
    preds.parent.mkdir(parents=True, exist_ok=True)
    preds.write_text(json.dumps(
        {"instance_id": instance_id, "model_name_or_path": eval_id, "model_patch": patch}) + "\n")
    proc = sh(sys.executable, "-m", "swebench.harness.run_evaluation",
              "-d", str(DATASET), "-p", str(preds), "-id", eval_id, "-i", instance_id,
              "--max_workers", "1", "--report_dir", str(RUNS / eval_id),
              check=False, cwd=ROOT)
    (RUNS / eval_id / "grade.log").write_text(proc.stdout + proc.stderr)
    report = read_json(EVAL_LOGS / eval_id / eval_id / instance_id / "report.json")
    return report[instance_id] if report else None


def summarize(report, patch):
    if not patch.strip():
        return {"status": "empty_patch", "resolved": False, "regression": False,
                "f2p_failed": None, "p2p_failed": 0}
    if report is None:
        return {"status": "harness_error"}  # includes patches that do not apply; see grade.log
    if "tests_status" not in report:
        # SWE-bench found no trustworthy results although the patch applied, e.g. the test
        # runner crashed with the patch (django-10554). Not resolved; whether PASS_TO_PASS tests
        # broke is unknown, since they did not run (the broader suite still measures regressions).
        return {"status": "tests_crashed", "resolved": False, "regression": None,
                "f2p_failed": None, "p2p_failed": None}
    ts = report["tests_status"]
    p2p_failed = ts["PASS_TO_PASS"]["failure"]
    return {
        "status": "graded",
        "resolved": report["resolved"],
        "f2p_passed": len(ts["FAIL_TO_PASS"]["success"]),
        "f2p_failed": len(ts["FAIL_TO_PASS"]["failure"]),
        "p2p_passed": len(ts["PASS_TO_PASS"]["success"]),
        "p2p_failed": len(p2p_failed),
        "p2p_failed_tests": p2p_failed,
        "regression": len(p2p_failed) > 0,
    }


def task_of(instance_id):
    return next(t for t in load_tasks() if t["instance_id"] == instance_id)


def grade_run(rid, ext=True):
    d = RUNS / rid
    meta = read_json(d / "meta.json")
    patch = (d / "patch_graded.diff").read_text()
    report = None if not patch.strip() else evaluate(meta["instance_id"], rid, patch)
    result = summarize(report, patch)
    if ext:
        result.update(regressions(task_of(meta["instance_id"]), patch, rid))
    (d / "grade.json").write_text(json.dumps(result, indent=2))
    return result


def add_ext(rid, force=False):
    """Add the extended-regression outcome to a graded run that lacks it, or (force) that has it
    from an older suite version."""
    d = RUNS / rid
    g = read_json(d / "grade.json")
    if g is None or ("ext_status" in g and (not force or g.get("ext_suite_version") == SUITE_VERSION)):
        return None
    g = {k: v for k, v in g.items() if not k.startswith("ext_")}
    meta = read_json(d / "meta.json")
    g.update(regressions(task_of(meta["instance_id"]), (d / "patch_graded.diff").read_text(), rid))
    (d / "grade.json").write_text(json.dumps(g, indent=2))
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", action="store_true")
    ap.add_argument("--split", choices=["pilot", "main"])
    ap.add_argument("--baselines", action="store_true", help="build the extended-suite baseline for every task")
    ap.add_argument("--regrade-ext", action="store_true", help="add extended-regression results to graded runs")
    ap.add_argument("--force", action="store_true", help="with --regrade-ext: also redo results from an older suite version")
    ap.add_argument("--runs", nargs="+", metavar="GLOB", help="with --regrade-ext: only runs whose id matches one of these")
    ap.add_argument("--repo", help="with --baselines: only this repository, e.g. sympy/sympy")
    ap.add_argument("--remove-images", action="store_true", help="delete each task image when done (saves disk, costs re-downloads)")
    args = ap.parse_args()

    if args.baselines:
        for t in load_tasks():
            if (args.split and t["split"] != args.split) or (args.repo and t["repo"] != args.repo):
                continue
            ensure_image(t["image"])
            t0 = time.time()
            try:
                b = baseline(t)
            except RuntimeError as e:  # e.g. the suite hangs on the original code
                print(f"{t['instance_id']}: NO BASELINE ({time.time() - t0:.0f}s): {e}", flush=True)
                continue
            print(f"{t['instance_id']}: {b['n_stable']} stable of {b['n_tests_base']} tests, "
                  f"{len(b['flaky'])} flaky, {len(b['changed_by_gold'])} changed by gold "
                  f"({time.time() - t0:.0f}s)", flush=True)
        return

    if args.regrade_ext:
        for d in sorted(RUNS.iterdir()):
            if args.runs and not any(fnmatch.fnmatch(d.name, g) for g in args.runs):
                continue
            g = add_ext(d.name, args.force) if (d / "meta.json").exists() else None
            if g:
                print(d.name, g.get("ext_status"), "regression" if g.get("ext_regression") else "ok",
                      g.get("ext_failed", [])[:5], flush=True)
        return

    if args.gold:
        rows = {json.loads(l)["instance_id"]: json.loads(l) for l in DATASET.read_text().splitlines()}
        bad = []
        for t in load_tasks():
            if args.split and t["split"] != args.split:
                continue
            iid = t["instance_id"]
            eid = f"gold__{iid}"
            if not (EVAL_LOGS / eid).exists():
                ensure_image(t["image"])
            r = summarize(evaluate(iid, eid, rows[iid]["patch"]), rows[iid]["patch"])
            ok = r.get("resolved") and not r.get("regression")
            print(f"ok  {iid}" if ok else f"BAD {iid} {r}", flush=True)
            if not ok:
                bad.append(iid)
            if args.remove_images:
                remove_image(t["image"])
        print(f"\n{len(bad)} task(s) failed gold validation", *bad, sep="\n  ")
        return

    for d in sorted(RUNS.iterdir()):
        meta = read_json(d / "meta.json")
        if meta and meta.get("status") == "done" and not (d / "grade.json").exists():
            print(d.name, grade_run(d.name))


if __name__ == "__main__":
    main()
