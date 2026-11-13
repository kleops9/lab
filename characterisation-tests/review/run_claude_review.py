"""Claude reviewer for the blind review (prereg §6). Uses Claude usage: run it yourself.
  .venv/bin/python review/run_claude_review.py --limit 1   # try one packet first
  .venv/bin/python review/run_claude_review.py             # the rest; resumable

Each packet is scored in its own fresh, tool-less Claude Code call (no memory of other packets), with
review/rubric.md as the system prompt and structured JSON output. Scores are appended to
review/scores_claude.csv; packets already scored are skipped. Stops at a usage limit; run again after
it resets.
"""

import argparse
import csv
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "scores_claude.csv"
FIELDS = ["review_id", "intent", "minimality", "readability", "consistency", "note"]
SCORE = {"type": "integer", "minimum": 1, "maximum": 5}
SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["intent", "minimality", "readability", "consistency", "note"],
          "properties": {"intent": SCORE, "minimality": SCORE, "readability": SCORE, "consistency": SCORE,
                         "note": {"type": "string"}}}
LIMIT_WORDS = ("usage limit", "session limit", "weekly limit", "hit your", "rate limit")


def score(packet, model, workdir):
    cmd = [shutil.which("claude") or "claude", "-p", "--model", model,
           "--output-format", "json", "--json-schema", json.dumps(SCHEMA),
           "--system-prompt", (HERE / "rubric.md").read_text(),
           "--tools", "", "--setting-sources", "", "--strict-mcp-config",
           "--disable-slash-commands", "--no-session-persistence"]
    p = subprocess.run(cmd, input=packet.read_text() + "\n\nScore this patch.", text=True,
                       capture_output=True, cwd=workdir, timeout=900, env={**__import__("os").environ, "DISABLE_AUTOUPDATER": "1"})
    try:
        res = json.loads(p.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"no JSON from claude (rc={p.returncode}): {(p.stdout + p.stderr)[-500:]}")
    if res.get("is_error"):
        text = str(res.get("result", ""))
        if res.get("api_error") == "usage_limit_reached" or any(w in text.lower() for w in LIMIT_WORDS):
            sys.exit(f"Claude usage limit reached ({text}). Run again after it resets.")
        raise RuntimeError(f"claude error: {text[:500]}")
    out = res.get("structured_output")
    if out is None:  # fall back to JSON in the text reply
        text = res.get("result", "")
        out = json.loads(text[text.index("{"): text.rindex("}") + 1])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--limit", type=int, default=0, help="score at most this many packets")
    args = ap.parse_args()
    done = set()
    if OUT.exists():
        done = {r["review_id"] for r in csv.DictReader(OUT.open())}
    else:
        OUT.write_text(",".join(FIELDS) + "\n")
    todo = [p for p in sorted((HERE / "packets").glob("R*.md")) if p.stem not in done]
    if args.limit:
        todo = todo[:args.limit]
    with tempfile.TemporaryDirectory() as workdir:  # empty folder: no CLAUDE.md or project files
        for packet in todo:
            s = score(packet, args.model, workdir)
            with OUT.open("a", newline="") as f:
                csv.DictWriter(f, FIELDS).writerow({"review_id": packet.stem, **{k: s[k] for k in FIELDS[1:]}})
            print(packet.stem, {k: s[k] for k in FIELDS[1:5]}, flush=True)
    print(f"{len(done) + len(todo)} of 80 scored -> {OUT}")


if __name__ == "__main__":
    main()
