"""Collect every finished task run into results/runs.csv, and every artifact into
results/artifacts.csv. Uses no Claude usage. Run from the lab folder:
  ../characterisation-tests/.venv/bin/python analysis/collect.py   (or .venv/bin/python)
"""

import json
import sys
from pathlib import Path

import pandas as pd

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ARTIFACTS, RUNS, read_json  # noqa: E402
from reading import measure  # noqa: E402


def runs():
    rows = []
    for d in sorted(RUNS.iterdir()) if RUNS.exists() else []:
        m = read_json(d / "meta.json")
        if not m or m.get("status") != "done":
            continue
        g = read_json(d / "grade.json") or {}
        u = m.get("usage", {})
        rows.append({
            "run": m["id"], "task": m["instance_id"], "repo": m["repo"], "split": m["split"],
            "condition": m["condition"], "rep": m["rep"],
            "resolved": g.get("resolved"), "regression": g.get("ext_regression"),
            "p2p_regression": g.get("regression"), "swe_status": g.get("status"),
            "total_tokens": m["total_tokens"], "input_tokens": u.get("input_tokens", 0),
            "cache_creation_tokens": u.get("cache_creation_input_tokens", 0),
            "cache_read_tokens": u.get("cache_read_input_tokens", 0),
            "output_tokens": u.get("output_tokens", 0), "notional_cost_usd": m["notional_cost_usd"],
            "turns": m["num_turns"], "wall_s": m["wall_s"],
            "hit_turn_limit": m.get("subtype") == "error_max_turns",
            "artifacts_edited": len(m.get("artifacts_edited", [])),
            "char_pass_final": m.get("char_pass_final"),
            "src_files_changed": len(m.get("src_files_graded", [])),
            **measure(d / "transcript.jsonl"),
        })
    return pd.DataFrame(rows)


def artifacts():
    rows = []
    for d in sorted(ARTIFACTS.iterdir()) if ARTIFACTS.exists() else []:
        for kind in ("spec", "tests"):
            m = read_json(d / kind / "meta.json")
            if m:
                rows.append({"task": d.name, "kind": kind, "status": m["status"],
                             "total_tokens": m.get("total_tokens"), "replies": m.get("replies"),
                             "notional_cost_usd": m.get("notional_cost_usd"), "words": m.get("words"),
                             "lines": m.get("lines"), "chars": m.get("chars"),
                             "gate_pass_first": m.get("gate_pass_first"),
                             "gate_pass_after_retry": m.get("gate_pass_after_retry"),
                             "dropped_test_files": len(m.get("dropped_test_files", [])),
                             "attempt": m.get("attempt")})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    (LAB / "results").mkdir(exist_ok=True)
    r, a = runs(), artifacts()
    r.to_csv(LAB / "results" / "runs.csv", index=False)
    a.to_csv(LAB / "results" / "artifacts.csv", index=False)
    print(f"{len(r)} runs, {len(a)} artifacts")
    if len(r):
        print(r.groupby("condition")[["total_tokens", "replies", "chars_source", "chars_artifact",
                                      "resolved"]].mean().round(2).to_string())
