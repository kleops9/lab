"""Run the agent for every planned run of a split, grade it, and clean up.

Resumable: finished runs are skipped. Stops on a Claude usage limit; run it again later.

Usage:
  uv run scripts/run.py --split pilot --dry-run     # show the plan
  uv run scripts/run.py --split pilot               # run (and grade) everything pending
  uv run scripts/run.py --split pilot --max-runs 3  # stop after 3 agent runs
  uv run scripts/run.py --status
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections import Counter
from pathlib import Path

from common import (CFG, ROOT, RUNS, WORK, ensure_image, free_gb, load_dataset_rows, plan,
                    read_json, remove_image, sh)
from grade import grade_run

AGENT = CFG["agent"]
AGENT_TIMEOUT_S = 45 * 60
UID = "1000:1000"
OURS = ("SPEC.md", "t")
# characterization files the agent may add in phase 1: test_characterization*.py files, and
# anything inside a new test_characterization* directory (a Django test app needs models.py)
CHAR_FILE = re.compile(r"(^|/)test_characterization[^/]*(\.py$|/)")
# the ones the gate runs: test_characterization*.py, and test modules inside such a directory
CHAR_TEST = re.compile(r"(^|/)test_characterization[^/]*\.py$"
                       r"|(^|/)test_characterization[^/]*/([^/]+/)*tests?[^/]*\.py$")
TEST_PATH = re.compile(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*$|_tests?\.py$")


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


# ---------------------------------------------------------------- environment

def make_workspace(run, ws):
    """Copy /testbed out of the image, apply the coverage level, start a fresh git baseline."""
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
    if run["level"] == "removed":
        for f in run["task"]["removed_test_files"]:
            if is_test_module(f):  # keep support files (runtests.py, a test app's models.py)
                (ws / f).unlink(missing_ok=True)
    git = ["git", "-C", str(ws), "-c", "user.name=lab", "-c", "user.email=lab@localhost"]
    sh(*git, "init", "-q")
    (ws / ".git" / "info" / "exclude").write_text("t\n")
    sh(*git, "add", "-A")
    sh(*git, "commit", "-q", "-m", "base", "--no-verify")


def start_container(run, ws):
    name = "cht-" + hashlib.sha1(run["id"].encode()).hexdigest()[:12]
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
    # (pylint-8898: a stale distutils-precedence.pth), which the grading environment has too;
    # it goes to stderr, so it can land before or after "ok"
    if rc != 0 or "ok" not in [l.strip() for l in text.splitlines()]:
        sh("docker", "rm", "-f", name, check=False)
        raise RuntimeError(f"container smoke test failed (rc={rc}): {text[-500:]}")
    return name


# ---------------------------------------------------------------- agent

def build_prompt(run, rows):
    base = (ROOT / "prompts" / "base.md").read_text()
    method = (ROOT / "prompts" / f"{run['condition']}.md").read_text().strip()
    return (base.replace("{repo}", run["task"]["repo"])
                .replace("{problem_statement}", rows[run["task"]["instance_id"]]["problem_statement"].strip())
                .replace("{method}", method))


def max_turns_for(run):
    if run["condition"] != "A_prime":
        return AGENT["max_turns_default"]
    if AGENT["max_turns_matched"]:
        return AGENT["max_turns_matched"]
    if run["task"]["split"] == "main":
        raise SystemExit("set agent.max_turns_matched in config.toml (B's mean pilot turns) before the main run")
    turns = [m["num_turns"] for m in iter_meta() if m.get("condition") == "B"
             and m.get("split") == "pilot" and m.get("status") == "done" and m.get("num_turns")]
    if not turns:
        raise SystemExit("no finished pilot B runs yet to set the A′ turn limit")
    return round(statistics.mean(turns))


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
    """One Claude Code call. Calls of a run share one session, so later phases keep the context.
    Each call's events are appended to transcript.jsonl after a lab_phase marker line."""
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
    # Read stdout through a pipe and write it ourselves (streamed, so the transcript fills live).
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
    init, result, tools = parse_lines(lines)
    return {"phase": phase, "status": classify(rc, stderr, result), "returncode": rc,
            "wall_s": round(time.time() - t0), "stderr": stderr, "init": init, "result": result,
            "tools": tools}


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
    init, result, tool_uses = {}, None, Counter()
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
            for block in ev.get("message", {}).get("content", []):
                if block.get("type") == "tool_use":
                    name = block["name"]
                    cmd = (block.get("input") or {}).get("command", "")
                    if name == "Bash" and cmd.split():
                        name = "Bash:" + cmd.split()[0]
                    tool_uses[name] += 1
    return init, result, tool_uses


# Claude Code 2.1.301 says "You've hit your session limit · resets 2am (Europe/Amsterdam)",
# which the older wording below missed: 291 main runs on 2026-11-05 were logged as crashed.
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


# ---------------------------------------------------------------- patches

def extract_patches(ws, out_dir):
    git = ["git", "-C", str(ws)]
    sh(*git, "add", "-A")
    full = sh(*git, "diff", "--cached", "--no-color").stdout
    changed = sh(*git, "diff", "--cached", "--name-only").stdout.split()
    src = [f for f in changed if f not in OURS and not TEST_PATH.search(f) and not CHAR_FILE.search(f)]
    graded = sh(*git, "diff", "--cached", "--no-color", "--", *src).stdout if src else ""
    (out_dir / "patch_full.diff").write_text(full)
    (out_dir / "patch_graded.diff").write_text(graded)
    if (ws / "SPEC.md").exists():
        shutil.copy(ws / "SPEC.md", out_dir / "SPEC.md")
    chars = [f for f in changed if CHAR_TEST.search(f) and (ws / f).exists()]
    for f in [f for f in changed if CHAR_FILE.search(f) and (ws / f).exists()]:
        dest = out_dir / "characterization" / f
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ws / f, dest)
    return {"files_changed": changed, "src_files_graded": src, "char_test_files": chars}


def changed_files(ws):
    sh("git", "-C", str(ws), "add", "-A")
    return sh("git", "-C", str(ws), "diff", "--cached", "--name-only").stdout.split()


def revert_non_test_edits(ws):
    """Phase 1 may only add characterization tests and SPEC.md; undo anything else."""
    reverted = []
    for f in changed_files(ws):
        if CHAR_FILE.search(f) or f == "SPEC.md":
            continue
        if sh("git", "-C", str(ws), "cat-file", "-e", f"HEAD:{f}", check=False).returncode == 0:
            sh("git", "-C", str(ws), "checkout", "HEAD", "--", f)
        else:
            sh("git", "-C", str(ws), "rm", "-q", "-f", "--cached", "--ignore-unmatch", f)
            (ws / f).unlink(missing_ok=True)
        reverted.append(f)
    return reverted


def gate(run, ws):
    """Do the characterization tests written so far pass on the (still unchanged) code?"""
    chars = [f for f in changed_files(ws) if CHAR_TEST.search(f) and (ws / f).exists()]
    if not chars:
        return False, "No test_characterization*.py files were found."
    p = subprocess.run(["./t", *char_test_cmd(run["task"]["repo"], chars)], cwd=ws, text=True,
                       capture_output=True)
    return p.returncode == 0, (p.stdout + p.stderr)[-3000:]


def char_test_cmd(repo, files):
    if repo == "django/django":
        modules = [f.removeprefix("tests/").removesuffix(".py").replace("/", ".") for f in files]
        return ["python", "tests/runtests.py", "--parallel", "1", *modules]
    if repo == "sympy/sympy":  # the sympy images have no pytest
        return ["bin/test", "-C", *files]
    return ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", *files]


def check_char_tests(run, ws, patches, out_dir):
    """Protocol fidelity: do the agent's characterization tests pass on the final code and on the
    original code? Characterization tests should pass on both unless the issue changes the
    behaviour they pin down."""
    chars = patches["char_test_files"]
    if not chars:
        return {"char_pass_final": None, "char_pass_base": None}
    cmd = ["./t", *char_test_cmd(run["task"]["repo"], chars)]
    log = []

    def passes(label):
        p = subprocess.run(cmd, cwd=ws, text=True, capture_output=True)
        log.append(f"==== {label}: rc={p.returncode}\n{p.stdout[-6000:]}{p.stderr[-6000:]}")
        return p.returncode == 0

    final_ok = passes("final code")
    # put the original source files back, run again, then restore the agent's version
    saved = {f: (ws / f).read_bytes() for f in patches["src_files_graded"] if (ws / f).exists()}
    try:
        for f in patches["src_files_graded"]:
            base = subprocess.run(["git", "-C", str(ws), "show", f"HEAD:{f}"], capture_output=True)
            if base.returncode == 0:
                (ws / f).write_bytes(base.stdout)
            else:
                (ws / f).unlink(missing_ok=True)  # file added by the agent
        base_ok = passes("original code")
    finally:
        for f, data in saved.items():
            (ws / f).write_bytes(data)
    (out_dir / "char_tests.log").write_text("\n".join(log))
    return {"char_pass_final": final_ok, "char_pass_base": base_ok}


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
            # relative paths with ".." only count if they climb above the repository root, from the
            # root and from every relative directory the same command cds into (`cd tests && ../x`)
            raw = "\n".join(str(v) for v in block.get("input", {}).values())  # unescaped newlines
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
    prompt = build_prompt(run, rows)
    (out_dir / "prompt.md").write_text(prompt)
    meta = {"id": run["id"], "instance_id": run["task"]["instance_id"], "repo": run["task"]["repo"],
            "split": run["task"]["split"], "level": run["level"], "condition": run["condition"],
            "rep": run["rep"], "max_turns": max_turns_for(run), "claude_bin": check_claude_bin(),
            "claude_version": sh(check_claude_bin(), "--version", check=False).stdout.strip(),
            "started": time.strftime("%Y-%m-%dT%H:%M:%S")}
    container = None
    session = str(uuid.uuid4())
    try:
        make_workspace(run, ws)
        container = start_container(run, ws)
        (out_dir / "transcript.jsonl").write_text("")
        calls = []
        budget = meta["max_turns"]

        def call(text, phase):
            """Run one phase; True if the run can go on to another phase."""
            left = budget - sum(turns(c) for c in calls)
            c = run_agent(ws, text, out_dir, phase, left, session, resume=bool(calls))
            calls.append(c)
            return c["status"] == "done" and left - turns(c) > 0

        if run["condition"] in ("B", "C"):
            # Harness-enforced characterization: phase 1 writes tests only, the harness checks
            # they pass on the unchanged code (one retry with the failure output), then phase 2.
            if call(prompt, "phase1"):
                reverted = revert_non_test_edits(ws)
                ok, check = gate(run, ws)
                meta["gate_pass_first"] = ok
                go_on = True
                if not ok:
                    retry = (ROOT / "prompts" / "gate_retry.md").read_text().replace("{check}", check)
                    go_on = call(retry, "phase1_retry")
                    reverted += revert_non_test_edits(ws)
                    meta["gate_pass_after_retry"] = gate(run, ws)[0] if calls[-1]["status"] == "done" else None
                meta["phase1_reverted"] = reverted
                # keep the tests as they stood at the gate (phase 2 may update intended changes)
                for f in changed_files(ws):
                    if CHAR_FILE.search(f) and (ws / f).exists():
                        dest = out_dir / "characterization_phase1" / f
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy(ws / f, dest)
                if go_on:
                    call((ROOT / "prompts" / f"{run['condition']}_phase2.md").read_text(), "phase2")
        else:
            call(prompt, "single")

        bad = [c["status"] for c in calls if c["status"] != "done"]
        status = bad[0] if bad else "done"
        tools = sum((c["tools"] for c in calls), Counter())
        usage = Counter()
        for c in calls:
            for k, v in ((c["result"] or {}).get("usage") or {}).items():
                if isinstance(v, (int, float)):
                    usage[k] += v
        init = calls[0]["init"]
        meta.update(status=status, returncode=calls[-1]["returncode"],
                    wall_s=sum(c["wall_s"] for c in calls),
                    stderr_tail=next((c["stderr"] for c in reversed(calls) if c["stderr"]), "")[-2000:],
                    model=init.get("model"), tools_available=init.get("tools"), tool_uses=dict(tools),
                    outside_paths=audit_paths(out_dir / "transcript.jsonl", ws),
                    num_turns=sum(turns(c) for c in calls), usage=dict(usage),
                    subtype=(calls[-1]["result"] or {}).get("subtype"),
                    notional_cost_usd=sum((c["result"] or {}).get("total_cost_usd") or 0 for c in calls),
                    phases=[{"phase": c["phase"], "status": c["status"], "num_turns": turns(c),
                             "subtype": (c["result"] or {}).get("subtype"), "wall_s": c["wall_s"]}
                            for c in calls])
        if status == "done":
            patches = extract_patches(ws, out_dir)
            meta.update(patches)
            meta.update(check_char_tests(run, ws, patches, out_dir))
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
    c = Counter((m["split"], m["level"], m["condition"], m["status"]) for m in iter_meta())
    for split in ("pilot", "main"):
        total = len(plan(split))
        done = sum(v for k, v in c.items() if k[0] == split and k[3] == "done")
        print(f"{split}: {done}/{total} runs done")
    for k, v in sorted(c.items()):
        print("  ", *k, v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["pilot", "main"])
    ap.add_argument("--max-runs", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--remove-images", action="store_true", help="delete each task image when done (saves disk, costs re-downloads)")
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args()
    if args.status:
        return status()
    if not args.split:
        ap.error("--split is required")

    runs = plan(args.split)
    if args.dry_run:
        for r in runs:
            print(("done " if is_done(r["id"]) else "     ") + r["id"])
        print(f"{len(runs)} runs, {sum(is_done(r['id']) for r in runs)} done")
        return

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
            line = f"  {meta['status']}  turns={meta.get('num_turns')}  {meta.get('wall_s')}s"
            if "gate_pass_first" in meta:
                line += f"  gate={meta['gate_pass_first']}"
                if meta.get("gate_pass_after_retry") is not None:
                    line += f"->retry={meta['gate_pass_after_retry']}"
            if meta.get("char_test_files"):
                line += f"  char_tests: base={meta['char_pass_base']} final={meta['char_pass_final']}"
            if meta["status"] == "done":
                g = grade_run(r["id"])
                line += f"  resolved={g.get('resolved')} regression={g.get('regression')} ({g['status']})"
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
