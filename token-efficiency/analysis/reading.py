"""What an agent read, from its transcript: the mechanism outcome of the study.

Every tool result is put in one category by the call that produced it:
- source:   Read of a file that is neither a test nor an artifact; Grep and Glob; shell commands
            that read or list files (cat, sed -n, grep, find, ls, ...) and do not name an artifact
- artifact: Read of SPEC.md or a test_characterization* file, or a shell read that names one
- tests:    Read of other test files
- test_run: shell commands that run tests (pytest, bin/test, runtests.py, ...)
- other:    edits, writes and every other command
Sizes are characters of tool output. "Carried" sizes weight each result by the number of model
calls that follow it (plus one), since every later call re-sends it as context: an estimate of
the tokens it cost, at about 3.5 characters per token.

Works on transcripts of this lab and of characterisation-tests.
"""

import json
import re

WORKSPACE = re.compile(r"-work/[^/]+/(.*)")
TEST_RUN = re.compile(r"pytest|bin/test|runtests|manage\.py test|unittest")
SHELL_READ = re.compile(r"\b(cat|grep|egrep|rg|sed|head|tail|find|ls|awk|less|wc|nl|tree)\b")
ARTIFACT = re.compile(r"(^|/)SPEC\.md$|(^|/)test_characterization")
ARTIFACT_IN_CMD = re.compile(r"SPEC\.md|test_characterization")
TEST_FILE = re.compile(r"(^|/)(tests?|testing)/|(^|/)test[^/]*\.py$|_tests?\.py$|(^|/)conftest\.py$")
CHARS_PER_TOKEN = 3.5
CATS = ("source", "artifact", "tests", "test_run", "other")


def rel(path):
    m = WORKSPACE.search(path or "")
    return m.group(1) if m else (path or "")


def classify(name, inp):
    """(category, relative path or None) of one tool call."""
    if name == "Read":
        p = rel(inp.get("file_path", ""))
        if ARTIFACT.search(p):
            return "artifact", p
        return ("tests" if TEST_FILE.search(p) else "source"), p
    if name in ("Grep", "Glob"):
        target = rel(inp.get("path", "") or "") + " " + (inp.get("glob") or "")
        return ("artifact" if ARTIFACT_IN_CMD.search(target) else "source"), None
    if name == "Bash":
        cmd = inp.get("command", "")
        if TEST_RUN.search(cmd):
            return "test_run", None
        if SHELL_READ.search(cmd):
            return ("artifact" if ARTIFACT_IN_CMD.search(cmd) else "source"), None
    return "other", None


def result_text(block):
    t = block.get("content")
    if isinstance(t, list):
        t = "".join(x.get("text", "") for x in t if isinstance(x, dict))
    return t or ""


def measure(transcript):
    """Reading measures of one run (all phases of its transcript)."""
    calls, events, msg_ids = {}, [], []
    src_files, test_cmds = set(), []
    for line in open(transcript):
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "assistant":
            m = ev["message"]
            if not msg_ids or msg_ids[-1] != m["id"]:
                msg_ids.append(m["id"])
            for b in m.get("content", []):
                if b.get("type") != "tool_use":
                    continue
                cat, path = classify(b["name"], b.get("input") or {})
                calls[b["id"]] = cat
                if cat == "source" and path:
                    src_files.add(path)
                if cat == "test_run":
                    test_cmds.append(b["input"].get("command", ""))
        elif ev.get("type") == "user" and isinstance(ev["message"].get("content"), list):
            for b in ev["message"]["content"]:
                if b.get("type") == "tool_result":
                    events.append((len(msg_ids), calls.get(b.get("tool_use_id"), "other"), len(result_text(b))))
    n = len(msg_ids)
    out = {"replies": n, "n_src_files_read": len(src_files),
           "ran_char_tests": any(ARTIFACT_IN_CMD.search(c) for c in test_cmds)}
    for c in CATS:
        out[f"calls_{c}"] = sum(1 for _, k, _ in events if k == c)
        out[f"chars_{c}"] = sum(s for _, k, s in events if k == c)
        out[f"carried_{c}"] = round(sum(s * (n - pos + 1) for pos, k, s in events if k == c) / CHARS_PER_TOKEN)
    out["read_artifact"] = out["calls_artifact"] > 0
    return out
