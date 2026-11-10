"""Write each task's artifacts: a spec (SPEC.md) and characterization tests of the code in the
task's directories, each in its own Claude Code session that never sees the issue.

The workspace is the same one the task runs use (module tests deleted, no artifacts). Edits to
anything other than the artifact are undone. Tests must pass on the unchanged code: if they do
not, the session gets the failure output once (as condition B's gate did in
characterisation-tests); test modules that still fail are then dropped one by one. A task whose
tests artifact ends up empty gets one fresh attempt.

Resumable: finished artifacts are skipped. Stops on a Claude usage limit.

Usage:
  ../.venv/bin/python make_artifacts.py --split pilot --dry-run
  ../.venv/bin/python make_artifacts.py --split pilot --max-sessions 1
  ../.venv/bin/python make_artifacts.py --split pilot [--kind spec|tests]
"""

import argparse
import json
import shutil
import sys
import time
import uuid

from common import (CFG, ROOT, WORK, ensure_image, free_gb, load_tasks, read_json, sh, task_dirs)
from run import (AGENT, CHAR_FILE, CHAR_TEST, audit_paths, changed_files, check_claude_bin,
                 code_list, forget_session, make_workspace, run_agent, run_char_tests, spec_dir,
                 start_container, summarize_calls, tests_dir)

ART = CFG["artifacts"]
MAX_ATTEMPTS = 2


def fill(name, task):
    text = (ROOT / "prompts" / name).read_text()
    return (text.replace("{repo}", task["repo"])
                .replace("{dirs}", code_list(d + "/" for d in task_dirs(task)))
                .replace("{max_words}", f"{ART['spec_max_words']:,}")
                .replace("{max_lines}", str(ART["tests_max_lines"])))


def revert_except(ws, keep):
    """Undo every change except files for which keep(path) is true."""
    reverted = []
    for f in changed_files(ws):
        if keep(f):
            continue
        if sh("git", "-C", str(ws), "cat-file", "-e", f"HEAD:{f}", check=False).returncode == 0:
            sh("git", "-C", str(ws), "checkout", "HEAD", "--", f)
        else:
            sh("git", "-C", str(ws), "rm", "-q", "-f", "--cached", "--ignore-unmatch", f)
            (ws / f).unlink(missing_ok=True)
        reverted.append(f)
    return reverted


def char_files(ws):
    files = [f for f in changed_files(ws) if CHAR_FILE.search(f) and (ws / f).exists()]
    return files, [f for f in files if CHAR_TEST.search(f)]


def session(task, kind, out):
    """Run one artifact session in a fresh workspace; returns (meta, ws, container, calls, sid)."""
    run = {"task": task, "id": f"{task['instance_id']}__gen_{kind}"}
    ws = WORK / run["id"]
    make_workspace(run, ws)
    container = start_container(run, ws)
    prompt = fill(f"gen_{kind}.md", task)
    (out / "prompt.md").write_text(prompt)
    (out / "transcript.jsonl").write_text("")
    sid = str(uuid.uuid4())
    calls = [run_agent(ws, prompt, out, kind, AGENT["max_turns_artifact"], sid, resume=False)]
    return ws, container, calls, sid


def make_spec(task):
    out = spec_dir(task["instance_id"])
    out.mkdir(parents=True, exist_ok=True)
    meta = {"kind": "spec", "instance_id": task["instance_id"], "dirs": task_dirs(task),
            "started": time.strftime("%Y-%m-%dT%H:%M:%S")}
    ws = container = sid = None
    try:
        ws, container, calls, sid = session(task, "spec", out)
        meta.update(summarize_calls(calls))
        meta["outside_paths"] = audit_paths(out / "transcript.jsonl", ws)
        if meta["status"] == "done":
            meta["reverted"] = revert_except(ws, lambda f: f == "SPEC.md")
            if (ws / "SPEC.md").exists():
                text = (ws / "SPEC.md").read_text()
                (out / "SPEC.md").write_text(text)
                meta.update(words=len(text.split()), chars=len(text))
            else:
                meta["status"] = "no_spec"
    except Exception as e:
        meta.update(status="env_error", error=repr(e))
    finally:
        cleanup(ws, container, sid)
        (out / "meta.json").write_text(json.dumps(meta, indent=2))
    return meta


def make_tests(task, attempt):
    out = tests_dir(task["instance_id"])
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    meta = {"kind": "tests", "instance_id": task["instance_id"], "dirs": task_dirs(task),
            "attempt": attempt, "started": time.strftime("%Y-%m-%dT%H:%M:%S")}
    ws = container = sid = None
    repo = task["repo"]
    try:
        ws, container, calls, sid = session(task, "tests", out)
        reverted = []
        if calls[-1]["status"] == "done":
            reverted = revert_except(ws, lambda f: bool(CHAR_FILE.search(f)))
            files, tests = char_files(ws)
            ok, log = run_char_tests(repo, ws, tests) if tests else (False, "No test_characterization*.py files were found.")
            meta["gate_pass_first"] = ok
            if not ok:
                retry = (ROOT / "prompts" / "gen_tests_retry.md").read_text().replace("{check}", log[-3000:])
                calls.append(run_agent(ws, retry, out, "tests_retry", AGENT["max_turns_artifact"], sid, resume=True))
                reverted += revert_except(ws, lambda f: bool(CHAR_FILE.search(f)))
                files, tests = char_files(ws)
                ok, log = run_char_tests(repo, ws, tests) if tests else (False, "none")
                meta["gate_pass_after_retry"] = ok
            if not ok and tests:  # drop the test modules that still fail on their own
                dropped = [f for f in tests if not run_char_tests(repo, ws, [f])[0]]
                for f in dropped:
                    (ws / f).unlink()
                files, tests = char_files(ws)
                ok = bool(tests) and run_char_tests(repo, ws, tests)[0]
                meta["dropped_test_files"] = dropped
            meta["reverted"] = reverted
        meta.update(summarize_calls(calls))
        meta["outside_paths"] = audit_paths(out / "transcript.jsonl", ws)
        if meta["status"] == "done":
            if not ok:
                meta["status"] = "no_tests"
            else:
                for f in files:
                    dest = out / "files" / f
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ws / f, dest)
                meta.update(files=files, test_files=tests,
                            lines=sum(len((ws / f).read_text().splitlines()) for f in files),
                            chars=sum(len((ws / f).read_text()) for f in files))
    except Exception as e:
        meta.update(status="env_error", error=repr(e))
    finally:
        cleanup(ws, container, sid)
        (out / "meta.json").write_text(json.dumps(meta, indent=2))
    return meta


def cleanup(ws, container, sid):
    if container:
        sh("docker", "rm", "-f", container, check=False)
    if sid:
        forget_session(sid)
    if ws:
        shutil.rmtree(ws, ignore_errors=True)


def pending(task, kind):
    m = read_json((spec_dir if kind == "spec" else tests_dir)(task["instance_id"]) / "meta.json") or {}
    if m.get("status") == "done":
        return False
    return not (kind == "tests" and m.get("status") == "no_tests" and m.get("attempt", 1) >= MAX_ATTEMPTS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["pilot", "main"], required=True)
    ap.add_argument("--kind", choices=["spec", "tests"], help="only this kind (default: both)")
    ap.add_argument("--task", help="only this task (instance id)")
    ap.add_argument("--max-sessions", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    kinds = [args.kind] if args.kind else ["spec", "tests"]
    todo = [(t, k) for t in load_tasks() if t["split"] == args.split for k in kinds
            if pending(t, k) and (not args.task or t["instance_id"] == args.task)]
    if args.dry_run:
        for t, k in todo:
            print(f"{k:5s} {t['instance_id']}  {code_list(task_dirs(t))}")
        print(f"{len(todo)} artifact session(s) pending")
        return
    check_claude_bin()
    for n, (t, k) in enumerate(todo):
        if args.max_sessions and n >= args.max_sessions:
            print(f"stopped after {n} sessions (--max-sessions)")
            return
        if free_gb() < CFG["disk"]["min_free_gb"]:
            sys.exit(f"free disk below {CFG['disk']['min_free_gb']} GB; stopping")
        ensure_image(t["image"])
        print(f"[{time.strftime('%H:%M')}] {k} {t['instance_id']}", flush=True)
        if k == "spec":
            m = make_spec(t)
            size = f"words={m.get('words')}"
        else:
            prev = read_json(tests_dir(t["instance_id"]) / "meta.json") or {}
            # a usage-limit stop or crash is not an attempt; an empty tests artifact is
            attempt = prev.get("attempt", 0) + 1 if prev.get("status") == "no_tests" else prev.get("attempt", 1)
            m = make_tests(t, attempt)
            size = (f"lines={m.get('lines')} gate={m.get('gate_pass_first')}"
                    f"->{m.get('gate_pass_after_retry')} dropped={len(m.get('dropped_test_files', []))}")
        print(f"  {m['status']}  replies={m.get('replies')}  tokens={m.get('total_tokens')}  {size}", flush=True)
        if m.get("outside_paths"):
            print(f"  WARNING: paths outside the workspace: {m['outside_paths']}")
        if m["status"] == "limited":
            sys.exit("Claude usage limit reached. Run the same command again after it resets.")
    print("done")


if __name__ == "__main__":
    main()
