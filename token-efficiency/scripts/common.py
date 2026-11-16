"""Shared paths, config and task loading."""

import json
import random
import shutil
import subprocess
import tomllib
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
CFG = tomllib.loads((ROOT / "config.toml").read_text())
TASK_SET = CFG["design"]["task_set"]
TASKS = ROOT / "tasks" / TASK_SET  # selected.jsonl, dataset.jsonl (gold patches), baselines/
RUNS = ROOT / CFG["paths"]["runs"]
ARTIFACTS = ROOT / CFG["paths"]["artifacts"]
# Workspaces live outside the lab folder so the agent cannot reach gold patches in tasks/ or
# other runs' logs; they must be under $HOME (not hidden) because Docker is a snap.
WORK = Path.home() / "tokeff-work"


def sh(*cmd, check=True, **kw):
    return subprocess.run(cmd, check=check, text=True, capture_output=True, **kw)


def load_tasks():
    return [json.loads(l) for l in (TASKS / "selected.jsonl").read_text().splitlines()]


def load_dataset_rows():
    rows = [json.loads(l) for l in (TASKS / "dataset.jsonl").read_text().splitlines()]
    return {r["instance_id"]: r for r in rows}


def task_dirs(task):
    """The directories that hold the source files the reference fix changes. Every condition's
    prompt names them, and the spec and tests cover them, so the artifacts give no extra hint
    about where the change goes."""
    return sorted({str(PurePosixPath(f).parent) for f in task["src_files"]})


def run_id(task, condition, rep):
    return f"{task['instance_id']}__{condition}__r{rep}"


def plan(split):
    """All task runs for a split, in execution order: task by task (each image is pulled once),
    with the order of conditions and repeats shuffled within a task by a seed derived from it."""
    d = CFG["design"]
    reps = d["pilot_runs_per_cell"] if split == "pilot" else d["runs_per_cell"]
    # headroom: the follow-up check (prereg/headroom.md), N without the directory line (N0), on the main tasks
    task_split, conditions = ("main", ["N0"]) if split == "headroom" else (split, d["conditions"])
    runs = []
    for task in load_tasks():
        if task["split"] != task_split:
            continue
        cells = [(c, r) for c in conditions for r in range(1, reps + 1)]
        random.Random(f"{d['seed']}:{task['instance_id']}").shuffle(cells)
        runs += [dict(task=task, split=split, level=d["level"], condition=c, rep=r, id=run_id(task, c, r))
                 for c, r in cells]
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
