"""Recount turns, usage and cost from the transcript for runs whose agent call printed more than
one result event (a background task woke the agent after its final answer). Runs before the
parse_lines fix logged only the last result. Safe to run repeatedly."""
import json
from collections import Counter

from common import RUNS
from run import parse_lines


def phases_of(path):
    phases, cur = [], None
    for line in path.open():
        if '"lab_phase"' in line and json.loads(line).get("type") == "lab_phase":
            cur = []
            phases.append(cur)
        elif cur is not None:
            cur.append(line)
    return phases


for meta_path in sorted(RUNS.glob("*/meta.json")):
    d = meta_path.parent
    meta = json.loads(meta_path.read_text())
    if meta.get("status") != "done" or not (d / "transcript.jsonl").exists():
        continue
    parsed = [parse_lines(p) for p in phases_of(d / "transcript.jsonl")]
    if not any((r or {}).get("n_results", 1) > 1 for _, r, _ in parsed):
        continue
    usage, tools = Counter(), Counter()
    for _, r, t in parsed:
        tools += t
        for k, v in ((r or {}).get("usage") or {}).items():
            if isinstance(v, (int, float)):
                usage[k] += v
    old = meta["num_turns"]
    for ph, (_, r, _) in zip(meta["phases"], parsed):
        ph["num_turns"] = (r or {}).get("num_turns") or 0
    meta.update(num_turns=sum(ph["num_turns"] for ph in meta["phases"]), usage=dict(usage),
                tool_uses=dict(tools),
                notional_cost_usd=sum((r or {}).get("total_cost_usd") or 0 for _, r, _ in parsed),
                n_results=sum((r or {}).get("n_results", 1) for _, r, _ in parsed))
    meta_path.write_text(json.dumps(meta, indent=2))
    print(f"{d.name}: turns {old} -> {meta['num_turns']}")
