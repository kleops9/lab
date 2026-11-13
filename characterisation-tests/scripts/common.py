"""Shared paths, config and task loading."""

import json
import os
import random
import shutil
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = tomllib.loads((ROOT / "config.toml").read_text())
TASK_SET = os.environ.get("TASK_SET") or CFG["design"]["task_set"]
if TASK_SET not in CFG["sets"]:
    raise SystemExit(f"unknown task set {TASK_SET!r}; choose from {sorted(CFG['sets'])}")
SET = CFG["sets"][TASK_SET]
TASKS = ROOT / "tasks" / TASK_SET  # selected.jsonl, dataset.jsonl (gold patches), baselines/
RUNS = ROOT / SET["runs"]
# Workspaces live outside the lab folder so the agent cannot reach gold patches in tasks/ or
# other runs' logs; they must be under $HOME (not hidden) because Docker is a snap.
WORK = Path.home() / "chartests-work"


def sh(*cmd, check=True, **kw):
    return subprocess.run(cmd, check=check, text=True, capture_output=True, **kw)


def load_tasks():
    return [json.loads(l) for l in (TASKS / "selected.jsonl").read_text().splitlines()]


def load_dataset_rows():
    rows = [json.loads(l) for l in (TASKS / "dataset.jsonl").read_text().splitlines()]
    return {r["instance_id"]: r for r in rows}


def run_id(task, level, condition, rep):
    return f"{task['instance_id']}__{level}__{condition}__r{rep}"


def plan(split):
    """All runs for a split, in execution order.

    Tasks run one after another (so each image is pulled once and removed after). Within a
    task, the order of conditions and repeats is shuffled with a seed derived from the task.
    A′ runs go last because their turn limit may depend on B's turns. A task set's pilot can
    use a subset of the conditions (pilot_conditions).
    """
    d = CFG["design"]
    removed_conds = SET.get("pilot_conditions", d["conditions"]) if split == "pilot" else d["conditions"]
    runs = []
    for task in load_tasks():
        if task["split"] != split:
            continue
        reps = d["pilot_runs_per_cell"] if split == "pilot" else d["runs_per_cell"]
        cells = []
        for level in task["levels"]:
            conds = removed_conds if level == "removed" else ["A", "B"]
            cells += [(level, c, r) for c in conds for r in range(1, reps + 1)]
        random.Random(f"{d['seed']}:{task['instance_id']}").shuffle(cells)
        cells.sort(key=lambda c: c[1] == "A_prime")  # stable: keeps shuffle otherwise
        runs += [dict(task=task, level=l, condition=c, rep=r, id=run_id(task, l, c, r)) for l, c, r in cells]
    return runs


def ensure_image(image):
    if sh("docker", "image", "inspect", image, check=False).returncode != 0:
        print(f"  pulling {image}", flush=True)
        sh("docker", "pull", "-q", image)


def remove_image(image):
    sh("docker", "rmi", image, check=False)


def free_gb():
    return shutil.disk_usage(Path.home()).free / 1e9


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except FileNotFoundError:
        return default
