"""Secondary code metrics per run (prereg §4): change in cyclomatic complexity (radon) and duplicated
lines added. Usage (from the repo root; uses no Claude usage):
  .venv/bin/python analysis/code_metrics.py        # writes results/code_metrics.csv

The original files come from GitHub at the task's base commit (the images were deleted to save disk;
the agent's copy was the same files). Each graded patch is applied to them in memory, checking every
context and removed line against the original.

- cc_delta: total cyclomatic complexity (sum over all functions, methods and classes, radon) of the
  patched .py files minus that of the originals.
- dup_lines_added: added lines that are substantive (after stripping whitespace: not blank, not a
  comment, at least 12 characters, not just brackets or a bare keyword) and occur, identically after
  stripping, at least once more in the patched file. Counts copy-paste within a file, including copies
  of existing code.
"""

import json
import re
import urllib.request
from collections import Counter
from pathlib import Path

import pandas as pd
from radon.complexity import cc_visit
from unidiff import PatchSet

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache" / "sources"
MIN_LEN = 12
TRIVIAL = re.compile(r"^[\s()\[\]{},:;]*$|^(else|try|finally|pass|return|break|continue)\s*:?$")


def original(repo, commit, path):
    f = CACHE / repo.replace("/", "__") / commit / path
    if f.exists():
        return f.read_text()
    url = f"https://raw.githubusercontent.com/{repo}/{commit}/{path}"
    req = urllib.request.Request(url, headers={"User-Agent": "chartests-lab-metrics"})
    try:
        text = urllib.request.urlopen(req, timeout=60).read().decode("utf-8")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    return text


def apply(pf, old_text):
    """Patched text of one file, or raise if the patch does not match the original."""
    old = old_text.splitlines() if old_text else []
    new, pos = [], 0  # pos: index into old
    for h in pf:
        start = max(h.source_start - 1, 0)
        # like git apply, accept a hunk whose lines sit a little away from its stated position
        # (some gold patches are off by a few lines; agent patches always match at offset 0)
        src = [l.value.rstrip("\n").rstrip("\r") for l in h if l.is_context or l.is_removed]
        for off in sorted(range(-300, 301), key=abs):
            s = start + off
            if s >= pos and old[s:s + len(src)] == src:
                start = s
                break
        new.extend(old[pos:start])
        pos = start
        for line in h:
            v = line.value.rstrip("\n").rstrip("\r")
            if line.is_context or line.is_removed:
                if pos >= len(old) or old[pos] != v:
                    raise ValueError(f"{pf.path}: line {pos + 1} does not match")
                pos += 1
                if line.is_context:
                    new.append(v)
            elif line.is_added:
                new.append(v)
    new.extend(old[pos:])
    return "\n".join(new) + "\n"


def total_cc(text):
    return sum(b.complexity for b in cc_visit(text)) if text and text.strip() else 0


def substantive(line):
    s = line.strip()
    return len(s) >= MIN_LEN and not s.startswith("#") and not TRIVIAL.match(s)


def run_metrics(diff, repo, commit):
    cc_before = cc_after = dup = added_subst = 0
    for pf in PatchSet(diff):
        if not pf.path.endswith(".py"):
            continue
        old = None if pf.is_added_file else original(repo, commit, pf.source_file[2:])
        if old is None and not pf.is_added_file:
            raise ValueError(f"{pf.path}: not found at base commit")
        new = "" if pf.is_removed_file else apply(pf, old)
        cc_before += total_cc(old)
        cc_after += total_cc(new)
        counts = Counter(l.strip() for l in new.splitlines() if substantive(l))
        added = [l.value.strip() for h in pf for l in h if l.is_added and substantive(l.value)]
        added_subst += len(added)
        dup += sum(1 for a in added if counts[a] > 1)
    return {"cc_before": cc_before, "cc_after": cc_after, "cc_delta": cc_after - cc_before,
            "dup_lines_added": dup, "substantive_lines_added": added_subst}


def main():
    rows = {json.loads(l)["instance_id"]: json.loads(l) for l in (ROOT / "tasks/complex/dataset.jsonl").open()}
    runs = pd.read_csv(ROOT / "results" / "runs.csv")
    out = []
    for r in runs.itertuples():
        t = rows[r.task]
        diff = (ROOT / "runs_complex" / r.run / "patch_graded.diff").read_text()
        try:
            m = run_metrics(diff, t["repo"], t["base_commit"]) | {"metrics_error": ""}
        except (ValueError, SyntaxError) as e:
            m = {"metrics_error": str(e)[:200]}
        out.append({"run": r.run, **m})
    df = pd.DataFrame(out)
    df.to_csv(ROOT / "results" / "code_metrics.csv", index=False)
    print(f"{len(df)} runs -> results/code_metrics.csv; errors: {(df.metrics_error != '').sum()}")
    print(df[df.metrics_error != ""].head(10).to_string())


if __name__ == "__main__":
    main()
