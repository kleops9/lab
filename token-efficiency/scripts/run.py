"""Run the agent for every planned task run of a split, grade it, and clean up.

Every run gets the same issue, environment and turn limit; conditions differ only in which
artifacts (written beforehand by scripts/make_artifacts.py, without the issue) are in the
workspace and named in the prompt: N none, S SPEC.md, T characterization tests, ST both.

Resumable: finished runs are skipped. Stops on a Claude usage limit; run it again later.

Usage:
  ../.venv/bin/python run.py --split pilot --dry-run     # show the plan
  ../.venv/bin/python run.py --split pilot --max-runs 1  # one real run
  ../.venv/bin/python run.py --split pilot               # everything pending
  ../.venv/bin/python run.py --status
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections import Counter
from pathlib import Path

from common import (ARTIFACTS, CFG, ROOT, RUNS, WORK, ensure_image, free_gb, load_dataset_rows,
                    plan, read_json, remove_image, sh, task_dirs)

AGENT = CFG["agent"]
AGENT_TIMEOUT_S = 45 * 60
UID = "1000:1000"
OURS = ("SPEC.md", "t")
# characterization files: test_characterization*.py files, and anything inside a
# test_characterization* directory (a Django test app needs models.py)
CHAR_FILE = re.compile(r"(^|/)test_characterization[^/]*(\.py$|/)")
# the ones that hold tests
CHAR_TEST = re.compile(r"(^|/)test_characterization[^/]*\.py$"
                       r"|(^|/)test_characterization[^/]*/([^/]+/)*tests?[^/]*\.py$")
TEST_PATH = re.compile(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*$|_tests?\.py$")
USES_SPEC = {"S", "ST"}
USES_TESTS = {"T", "ST"}
NO_DIRS = {"N0"}  # prompt without the line naming the task's directories (prereg/headroom.md)


def is_test_module(path):
    """A file that holds tests (tests.py, test*.py), as opposed to test support files."""
    name = path.rsplit("/", 1)[-1]
    return name.endswith(".py") and name.startswith("test")


T_SCRIPT = """#!/bin/bash
# Runs a command inside this task's container, in the project environment.
# Output goes through pipes: snap Docker cannot write to a caller's file descriptors that point
# outside its confinement (Claude Code captures command output in files under /tmp).
# The time limit runs inside the container: snap confinement blocks signals from a host-side
# timeout to the docker client, so `timeout docker exec` never fires.
set -o pipefail
docker exec -u {uid} -e HOME=/tmp -w /testbed {container} \\
  bash -c 'source /opt/miniconda3/bin/activate testbed && exec timeout -k 10 900 "$@"' _ "$@" 2> >(cat >&2) | cat
"""


# ---------------------------------------------------------------- artifacts

def spec_dir(iid):
    return ARTIFACTS / iid / "spec"


def tests_dir(iid):
    return ARTIFACTS / iid / "tests"


def artifacts_ready(iid, condition):
    """True if every artifact this condition needs exists and passed its checks."""
    ok = True
    if condition in USES_SPEC:
        ok &= (read_json(spec_dir(iid) / "meta.json") or {}).get("status") == "done"
    if condition in USES_TESTS:
        ok &= (read_json(tests_dir(iid) / "meta.json") or {}).get("status") == "done"
    return ok


def place_artifacts(iid, condition, ws):
    """Copy this condition's artifacts into the workspace (before the base commit, so they are
    part of the original code and never show up in the agent's patch)."""
    placed = {"spec_file": None, "test_files": [], "artifact_files": []}
    if condition in USES_SPEC:
        shutil.copy(spec_dir(iid) / "SPEC.md", ws / "SPEC.md")
        placed["spec_file"] = "SPEC.md"
        placed["artifact_files"].append("SPEC.md")
    if condition in USES_TESTS:
        meta = read_json(tests_dir(iid) / "meta.json")
        for f in meta["files"]:
            dest = ws / f
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(tests_dir(iid) / "files" / f, dest)
        placed["test_files"] = meta["test_files"]
        placed["artifact_files"] += meta["files"]
    return placed


# ---------------------------------------------------------------- environment

def make_workspace(run, ws, condition=None):
    """Copy /testbed out of the image, delete the module's test files, add the condition's
    artifacts, and start a fresh git baseline."""
    if ws.exists():
        shutil.rmtree(ws)
    ws.parent.mkdir(parents=True, exist_ok=True)
    tmp = sh("docker", "create", run["task"]["image"]).stdout.strip()
    try:
        sh("docker", "cp", f"{tmp}:/testbed", str(ws))
    finally:
        sh("docker", "rm", tmp, check=False)

    # drop upstream history so the agent cannot find the real fix in git
    shutil.rmtree(ws / ".git")
    for f in run["task"]["removed_test_files"]:
        if is_test_module(f):  # keep support files (runtests.py, a test app's models.py)
            (ws / f).unlink(missing_ok=True)
    placed = place_artifacts(run["task"]["instance_id"], condition, ws) if condition else {}
    git = ["git", "-C", str(ws), "-c", "user.name=lab", "-c", "user.email=lab@localhost"]
    sh(*git, "init", "-q")
    (ws / ".git" / "info" / "exclude").write_text("t\n")
    sh(*git, "add", "-A")
    sh(*git, "commit", "-q", "-m", "base", "--no-verify")
    return placed


def start_container(run, ws):
    name = "tke-" + hashlib.sha1(run["id"].encode()).hexdigest()[:12]
    sh("docker", "rm", "-f", name, check=False)
    sh("docker", "run", "-d", "--name", name, "--network", "none", "--user", UID,
       "-e", "HOME=/tmp", "-v", f"{ws}:/testbed", run["task"]["image"], "sleep", "infinity")
    t = ws / "t"
    t.write_text(T_SCRIPT.format(uid=UID, container=name))
    t.chmod(0o755)
    # Claude Code's Bash tool captures output in a file under /tmp, so test ./t the same way.
    with tempfile.TemporaryFile("w+", dir="/tmp") as out:
        rc = subprocess.run(["./t", "python", "-c", "print('ok')"], cwd=ws, stdout=out,
                            stderr=subprocess.STDOUT).returncode
        out.seek(0)
        text = out.read()
    # an "ok" line anywhere: some images print a harmless startup warning on every python call
    if rc != 0 or "ok" not in [l.strip() for l in text.splitlines()]:
        sh("docker", "rm", "-f", name, check=False)
        raise RuntimeError(f"container smoke test failed (rc={rc}): {text[-500:]}")
    return name


# ---------------------------------------------------------------- agent

def code_list(paths):
    items = [f"`{p}`" for p in paths]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def build_prompt(run, rows, placed):
    base = (ROOT / "prompts" / "base.md").read_text()
    if run["condition"] in NO_DIRS:  # headroom check: the agent has to find the code itself
        base = base.replace("The code involved is in {dirs}.\n", "")
        assert "{dirs}" not in base
    method = (ROOT / "prompts" / f"{run['condition']}.md").read_text().strip()
    if placed.get("test_files"):
        method = method.replace("{test_files}", code_list(placed["test_files"]))
    return (base.replace("{repo}", run["task"]["repo"])
                .replace("{problem_statement}", rows[run["task"]["instance_id"]]["problem_statement"].strip())
                .replace("{dirs}", code_list(d + "/" for d in task_dirs(run["task"])))
                .replace("{method}", method))


def agent_settings():
    home = str(Path.home())
    # Deny reads of anything that holds gold patches, other runs, or personal data.
    deny = [f"Read(/{home}/Documents/**)", f"Read(/{home}/.cache/**)", f"Read(/{home}/.claude/**)",
            f"Read(/{ROOT}/**)", "WebFetch", "WebSearch"]
    # Read-only shell commands are allowed by default even in dontAsk mode and are not covered by
    # Read rules; block them on the host so file access goes through Read/Glob/Grep or ./t.
    deny += [f"Bash({c}:*)" for c in ("cat", "ls", "grep", "rg", "find", "head", "tail", "less",
                                      "more", "sed", "awk", "tree", "file", "stat", "wc", "cd", "git")]
    return json.dumps({"permissions": {"deny": deny}})


def run_agent(ws, prompt, out_dir, phase, max_turns, session, resume):
    """One Claude Code call. Calls of a session share its context. Each call's events are
    appended to transcript.jsonl after a lab_phase marker line."""
    cmd = [check_claude_bin(), "-p",
           "--model", AGENT["model"],
           "--max-turns", str(max_turns),
           "--output-format", "stream-json", "--verbose",
           "--permission-mode", "dontAsk",
           "--setting-sources", "project",
           "--strict-mcp-config",
           "--disable-slash-commands",
           *(["--resume", session] if resume else ["--session-id", session]),
           "--settings", agent_settings(),
           "--tools", "Read", "Edit", "Write", "Glob", "Grep", "Bash",
           "--allowedTools", "Read", "Edit", "Write", "Glob", "Grep", "Bash(./t:*)", "Bash(./t *)",
           "--disallowedTools", "WebFetch", "WebSearch", "Agent", "Task", "NotebookEdit"]
    env = {**os.environ, "DISABLE_AUTOUPDATER": "1"}  # the CLI version must not change mid-study
    t0 = time.time()
    proc = subprocess.Popen(cmd, cwd=ws, env=env, text=True, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    err = []
    threading.Thread(target=lambda: err.append(proc.stderr.read()), daemon=True).start()
    timer = threading.Timer(AGENT_TIMEOUT_S, proc.kill)
    timer.start()
    proc.stdin.write(prompt)
    proc.stdin.close()
    lines = []
    with open(out_dir / "transcript.jsonl", "a") as out:
        out.write(json.dumps({"type": "lab_phase", "phase": phase, "max_turns": max_turns}) + "\n")
        for line in proc.stdout:
            out.write(line)
            out.flush()
            lines.append(line)
    rc = proc.wait()
    timed_out = not timer.is_alive()
    timer.cancel()
    stderr = ("wall-clock timeout\n" if timed_out else "") + "".join(err)
    init, result, tools, replies = parse_lines(lines)
    return {"phase": phase, "status": classify(rc, stderr, result), "returncode": rc,
            "wall_s": round(time.time() - t0), "stderr": stderr, "init": init, "result": result,
            "tools": tools, "replies": replies}


def turns(call):
    return (call["result"] or {}).get("num_turns") or 0


def forget_session(session):
    for p in (Path.home() / ".claude" / "projects").glob(f"*/{session}.jsonl"):
        p.unlink(missing_ok=True)


def check_claude_bin():
    path = shutil.which(os.path.expanduser(AGENT["claude_bin"]))
    if not path:
        sys.exit(f"{AGENT['claude_bin']} not found")
    real = os.path.realpath(path)
    if path.startswith("/snap/") or real.startswith("/snap/") or real == "/usr/bin/snap":
        sys.exit(f"{path} is a strictly confined snap: it cannot write its output to files or run "
                 "docker for ./t. Install the official Claude Code build and set agent.claude_bin.")
    return path


def merge_results(prev, ev):
    if prev is None:
        return ev
    merged = dict(ev)
    merged["num_turns"] = (prev.get("num_turns") or 0) + (ev.get("num_turns") or 0)
    merged["total_cost_usd"] = (prev.get("total_cost_usd") or 0) + (ev.get("total_cost_usd") or 0)
    usage = dict(prev.get("usage") or {})
    for k, v in (ev.get("usage") or {}).items():
        usage[k] = usage.get(k, 0) + v if isinstance(v, (int, float)) else v
    merged["usage"] = usage
    merged["n_results"] = prev.get("n_results", 1) + 1
    return merged


def parse_lines(lines):
    """Init event, merged result event, tool-use counts, and the number of model replies (API
    calls: --max-turns counts these, while the result's num_turns counts tool round trips)."""
    init, result, tool_uses, msg_ids = {}, None, Counter(), set()
    for line in lines:
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            init = init or ev
        elif ev.get("type") == "result":
            # A background task the agent started can wake it after its final answer, giving a
            # second result event in the same call: count the turns, usage and cost of all of them.
            result = merge_results(result, ev)
        elif ev.get("type") == "assistant":
            msg_ids.add(ev.get("message", {}).get("id"))
            for block in ev.get("message", {}).get("content", []):
                if block.get("type") == "tool_use":
                    name = block["name"]
                    cmd = (block.get("input") or {}).get("command", "")
                    if name == "Bash" and cmd.split():
                        name = "Bash:" + cmd.split()[0]
                    tool_uses[name] += 1
    return init, result, tool_uses, len(msg_ids - {None})


LIMIT = re.compile(r"usage limit|rate limit|session limit|weekly limit|hit your .{0,20}limit"
                   r"|limit reached|resets? (at )?\d|resets? at|out of (extra )?usage", re.I)


def classify(rc, stderr, result):
    if result is None:
        return "limited" if LIMIT.search(stderr or "") else "crashed"
    if result.get("api_error") == "usage_limit_reached" or result.get("api_error_status") == 429:
        return "limited"
    if result.get("is_error") and result.get("subtype") != "error_max_turns":
        text = str(result.get("result", "")) + (stderr or "")
        return "limited" if LIMIT.search(text) else "crashed"
    return "done"


def summarize_calls(calls):
    """Status, effort and token totals over the Claude Code calls of one session."""
    bad = [c["status"] for c in calls if c["status"] != "done"]
    usage = Counter()
    for c in calls:
        for k, v in ((c["result"] or {}).get("usage") or {}).items():
            if isinstance(v, (int, float)):
                usage[k] += v
    total = sum(usage[k] for k in ("input_tokens", "cache_creation_input_tokens",
                                   "cache_read_input_tokens", "output_tokens"))
    init = calls[0]["init"] if calls else {}
    return dict(status=bad[0] if bad else "done", returncode=calls[-1]["returncode"] if calls else None,
                wall_s=sum(c["wall_s"] for c in calls),
                stderr_tail=next((c["stderr"] for c in reversed(calls) if c["stderr"]), "")[-2000:],
                model=init.get("model"), tools_available=init.get("tools"),
                tool_uses=dict(sum((c["tools"] for c in calls), Counter())),
                num_turns=sum(turns(c) for c in calls), replies=sum(c["replies"] for c in calls),
                usage=dict(usage), total_tokens=total,
                subtype=(calls[-1]["result"] or {}).get("subtype") if calls else None,
                notional_cost_usd=sum((c["result"] or {}).get("total_cost_usd") or 0 for c in calls),
                phases=[{"phase": c["phase"], "status": c["status"], "num_turns": turns(c),
                         "replies": c["replies"], "subtype": (c["result"] or {}).get("subtype"),
                         "wall_s": c["wall_s"]} for c in calls])


# ---------------------------------------------------------------- patches and checks

def changed_files(ws):
    sh("git", "-C", str(ws), "add", "-A")
    return sh("git", "-C", str(ws), "diff", "--cached", "--name-only").stdout.split()


def extract_patches(ws, out_dir, artifact_files):
    git = ["git", "-C", str(ws)]
    changed = changed_files(ws)
    full = sh(*git, "diff", "--cached", "--no-color").stdout
    src = [f for f in changed if f not in OURS and not TEST_PATH.search(f) and not CHAR_FILE.search(f)]
    graded = sh(*git, "diff", "--cached", "--no-color", "--", *src).stdout if src else ""
    (out_dir / "patch_full.diff").write_text(full)
    (out_dir / "patch_graded.diff").write_text(graded)
    return {"files_changed": changed, "src_files_graded": src,
            "artifacts_edited": sorted(set(changed) & set(artifact_files))}


def char_test_cmd(repo, files):
    if repo == "django/django":
        modules = [f.removeprefix("tests/").removesuffix(".py").replace("/", ".") for f in files]
        return ["python", "tests/runtests.py", "--parallel", "1", *modules]
    if repo == "sympy/sympy":  # the sympy images have no pytest
        return ["bin/test", "-C", *files]
    return ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", *files]


def run_char_tests(repo, ws, files):
    p = subprocess.run(["./t", *char_test_cmd(repo, files)], cwd=ws, text=True, capture_output=True)
    return p.returncode == 0, p.stdout + p.stderr


def audit_paths(path, ws):
    """Tool inputs that mention a path outside this run's workspace (possible leakage)."""
    hits = []
    for line in path.read_text().splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") != "assistant":
            continue
        for block in ev.get("message", {}).get("content", []):
            if block.get("type") != "tool_use":
                continue
            text = json.dumps(block.get("input", {}))
            for m in re.finditer(r"(~/|/home/[^\s\"']*|/root\b|/tmp/[^\s\"']*)", text):
                p = m.group(0)
                if not (p.startswith(str(ws)) or p.startswith("/tmp/")):  # container /tmp is HOME
                    hits.append(f"{block['name']}: {p}")
            raw = "\n".join(str(v) for v in block.get("input", {}).values())
            bases = ["."] + [d for d in re.findall(r"\bcd\s+([\w./-]+)", raw)
                             if not d.startswith("/") and not os.path.normpath(d).startswith("..")]
            for m in re.finditer(r"(?<![\w./-])[\w./-]*\.\./[\w./-]*", raw):
                if all(os.path.normpath(os.path.join(b, m.group(0))).startswith("..") for b in bases):
                    hits.append(f"{block['name']}: {m.group(0)}")
    return sorted(set(hits))


# ---------------------------------------------------------------- main loop

def iter_meta():
    if RUNS.exists():
        for d in RUNS.iterdir():
            m = read_json(d / "meta.json")
            if m:
                yield m


def is_done(rid):
    return (read_json(RUNS / rid / "meta.json") or {}).get("status") == "done"


def do_run(run, rows):
    out_dir = RUNS / run["id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    ws = WORK / run["id"]
    iid = run["task"]["instance_id"]
    meta = {"id": run["id"], "instance_id": iid, "repo": run["task"]["repo"],
            "split": run["split"], "level": run["level"], "condition": run["condition"],
            "rep": run["rep"], "max_turns": AGENT["max_turns"], "claude_bin": check_claude_bin(),
            "claude_version": sh(check_claude_bin(), "--version", check=False).stdout.strip(),
            "started": time.strftime("%Y-%m-%dT%H:%M:%S")}
    container = None
    session = str(uuid.uuid4())
    try:
        placed = make_workspace(run, ws, run["condition"])
        meta.update(placed)
        prompt = build_prompt(run, rows, placed)
        (out_dir / "prompt.md").write_text(prompt)
        container = start_container(run, ws)
        (out_dir / "transcript.jsonl").write_text("")
        calls = [run_agent(ws, prompt, out_dir, "single", AGENT["max_turns"], session, resume=False)]
        meta.update(summarize_calls(calls))
        meta["outside_paths"] = audit_paths(out_dir / "transcript.jsonl", ws)
        if meta["status"] == "done":
            meta.update(extract_patches(ws, out_dir, placed["artifact_files"]))
            if placed["test_files"]:  # do the provided tests still pass on the final code?
                ok, log = run_char_tests(run["task"]["repo"], ws, placed["test_files"])
                meta["char_pass_final"] = ok
                (out_dir / "char_tests.log").write_text(log[-12000:])
    except Exception as e:  # environment problem, not an agent outcome
        meta.update(status="env_error", error=repr(e))
    finally:
        if container:
            sh("docker", "rm", "-f", container, check=False)
        forget_session(session)
        shutil.rmtree(ws, ignore_errors=True)
        (out_dir / "meta.json").write_text(json.dumps(meta, indent=2))
    return meta


def status():
    c = Counter((m["split"], m["condition"], m["status"]) for m in iter_meta())
    for split in ("pilot", "main", "headroom"):
        total = len(plan(split))
        done = sum(v for k, v in c.items() if k[0] == split and k[2] == "done")
        print(f"{split}: {done}/{total} runs done")
    for k, v in sorted(c.items()):
        print("  ", *k, v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["pilot", "main", "headroom"])
    ap.add_argument("--task", help="only this task (instance id)")
    ap.add_argument("--max-runs", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--remove-images", action="store_true", help="delete each task image when done")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--no-grade", action="store_true", help="skip grading (grade later with grade.py)")
    ap.add_argument("--no-regress", action="store_true", help="grade with SWE-bench only, without the broader suite")
    args = ap.parse_args()
    if args.status:
        return status()
    if not args.split:
        ap.error("--split is required")

    runs = [r for r in plan(args.split) if not args.task or r["task"]["instance_id"] == args.task]
    missing = sorted({r["task"]["instance_id"] for r in runs
                      if not artifacts_ready(r["task"]["instance_id"], r["condition"])})
    if args.dry_run:
        for r in runs:
            print(("done " if is_done(r["id"]) else "     ") + r["id"])
        print(f"{len(runs)} runs, {sum(is_done(r['id']) for r in runs)} done; "
              f"{len(missing)} task(s) still need artifacts")
        return
    if missing:
        sys.exit(f"artifacts missing for {len(missing)} task(s), e.g. {missing[0]}; "
                 f"run make_artifacts.py --split {args.split} first")

    from grade import grade_run  # imports swebench; not needed for --dry-run or --status
    check_claude_bin()
    rows = load_dataset_rows()
    ran = 0
    by_task = {}
    for r in runs:
        by_task.setdefault(r["task"]["instance_id"], []).append(r)

    for iid, task_runs in by_task.items():
        pending = [r for r in task_runs if not is_done(r["id"])]
        image = task_runs[0]["task"]["image"]
        for r in pending:
            if args.max_runs and ran >= args.max_runs:
                print(f"stopped after {ran} runs (--max-runs)")
                return
            if free_gb() < CFG["disk"]["min_free_gb"]:
                sys.exit(f"free disk below {CFG['disk']['min_free_gb']} GB; stopping")
            ensure_image(image)
            print(f"[{time.strftime('%H:%M')}] {r['id']}", flush=True)
            meta = do_run(r, rows)
            ran += 1
            line = (f"  {meta['status']}  replies={meta.get('replies')}  "
                    f"tokens={meta.get('total_tokens')}  {meta.get('wall_s')}s")
            if meta.get("char_pass_final") is not None:
                line += f"  provided_tests_pass={meta['char_pass_final']}"
            if meta["status"] == "done" and not args.no_grade:
                g = grade_run(r["id"], ext=not args.no_regress)
                line += f"  resolved={g.get('resolved')} regression={g.get('ext_regression')} ({g['status']})"
            print(line, flush=True)
            if meta.get("outside_paths"):
                print(f"  WARNING: agent referenced paths outside its workspace: {meta['outside_paths']}")
            if meta["status"] == "limited":
                sys.exit("Claude usage limit reached. Run the same command again after it resets.")
            if meta["status"] in ("crashed", "env_error"):
                print(f"  see {RUNS / r['id'] / 'meta.json'}")
        if all(is_done(r["id"]) for r in task_runs) and args.remove_images:
            remove_image(image)
    print("all runs in this split are done")


if __name__ == "__main__":
    main()
