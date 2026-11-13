"""Blind-review packets (prereg §6). Usage (from the repo root):
  .venv/bin/python review/build_packets.py

Draws a stratified random sample of 80 successful runs at *removed* (20 per condition; the only level
with all four conditions), gives them random IDs R01..R80, and writes one Markdown packet each:
the issue, the original code around every change (from GitHub at the task's base commit), and the
graded source patch. The graded patch already leaves out SPEC.md, test_characterization* files and test
files. A random 40 of the IDs go to the author.

No key file is written: `key()` re-derives the ID -> run mapping from the seed, for the analysis
after scoring. Reviewers should not run it, or print it, before they have scored.
"""

import json
import re
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from unidiff import PatchSet

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "review"
PACKETS = HERE / "packets"
SEED = 20261109          # fixed when the packets were first built
PER_CONDITION = 20
AUTHOR_N = 40
CONTEXT = 25             # lines of original code shown around each change
CLUES = re.compile(r"characteri[sz]|\bspec\b|SPEC\.md|acceptance criteri", re.I)


def sample():
    df = pd.read_csv(ROOT / "results" / "runs.csv")
    pool = df[(df.level == "removed") & df.resolved].sort_values("run")
    rng = np.random.default_rng(SEED)
    picked = pd.concat([g.iloc[rng.choice(len(g), PER_CONDITION, replace=False)]
                        for _, g in pool.groupby("condition", sort=True)])
    order = rng.permutation(len(picked))
    picked = picked.iloc[order].reset_index(drop=True)
    picked["review_id"] = [f"R{i + 1:02d}" for i in range(len(picked))]
    author = sorted(rng.choice(picked.review_id.to_numpy(), AUTHOR_N, replace=False))
    return picked, author


def key():
    """review_id -> run, condition. For the analysis after scoring only."""
    picked, author = sample()
    return picked[["review_id", "run", "task", "condition"]].assign(author=picked.review_id.isin(author))


def fetch(repo, commit, path, cache={}):
    k = (repo, commit, path)
    if k not in cache:
        url = f"https://raw.githubusercontent.com/{repo}/{commit}/{path}"
        req = urllib.request.Request(url, headers={"User-Agent": "chartests-lab-review"})
        try:
            cache[k] = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace").splitlines()
        except Exception as e:  # a file the patch creates does not exist at the base commit
            cache[k] = None if "404" in str(e) else (_ for _ in ()).throw(e)
    return cache[k]


def context_blocks(pf, original):
    """Original-code excerpts around the hunks of one file (merged where they overlap)."""
    if original is None:
        return "*(new file)*\n"
    spans = []
    for h in pf:
        lo = max(1, h.source_start - CONTEXT)
        hi = min(len(original), h.source_start + max(h.source_length, 1) + CONTEXT)
        if spans and lo <= spans[-1][1] + 1:
            spans[-1][1] = max(spans[-1][1], hi)
        else:
            spans.append([lo, hi])
    out = []
    for lo, hi in spans:
        body = "\n".join(f"{n:5d}  {original[n - 1]}" for n in range(lo, hi + 1))
        out.append(f"Lines {lo}–{hi}:\n```python\n{body}\n```")
    return "\n\n".join(out) + "\n"


def main():
    rows = {json.loads(l)["instance_id"]: json.loads(l) for l in (ROOT / "tasks/complex/dataset.jsonl").open()}
    picked, author = sample()
    PACKETS.mkdir(parents=True, exist_ok=True)
    for old in PACKETS.glob("R*.md"):
        old.unlink()
    clue_hits = []
    for _, r in picked.iterrows():
        task = rows[r.task]
        diff = (ROOT / "runs_complex" / r.run / "patch_graded.diff").read_text()
        added = [l for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")]
        if any(CLUES.search(l) for l in added):
            clue_hits.append(r.review_id)
        parts = [f"# Patch {r.review_id}\n",
                 f"**Repository:** {task['repo']}\n",
                 "## Issue\n", task["problem_statement"].strip() + "\n",
                 "## Original code around the changes\n"]
        for pf in PatchSet(diff):
            parts.append(f"### `{pf.path}`\n")
            parts.append(context_blocks(pf, None if pf.is_added_file else fetch(task["repo"], task["base_commit"], pf.source_file[2:])))
        parts += ["## Patch\n", f"```diff\n{diff.rstrip()}\n```\n"]
        (PACKETS / f"{r.review_id}.md").write_text("\n".join(parts))
    (HERE / "author_ids.txt").write_text("\n".join(author) + "\n")
    cols = "review_id,intent,minimality,readability,consistency,note\n"
    author_csv = HERE / "scores_author.csv"
    if not author_csv.exists():
        author_csv.write_text(cols + "".join(f"{i},,,,,\n" for i in author))
    print(f"{len(picked)} packets in {PACKETS}; author subset of {len(author)} in {HERE / 'author_ids.txt'}")
    print("packets with condition-revealing words in added lines:", clue_hits or "none")


if __name__ == "__main__":
    main()
