# token-efficiency

This experiment tests whether a spec or characterization tests, written before a task starts, mean an AI coding agent reads less of the codebase and uses fewer tokens to resolve the task, without lowering task success. It uses the 71 complex SWE-bench tasks of [characterisation-tests](../characterisation-tests/). The design, hypotheses and analysis plan are in [prereg/preregistration.md](prereg/preregistration.md) (frozen 2026-11-10, after the pilot; pilot results in [results/pilot_findings.md](results/pilot_findings.md)). The main run is done: results in [results/main_findings.md](results/main_findings.md), and the write-up in [article/specs-and-tests-in-advance.md](article/specs-and-tests-in-advance.md). What that study's data already say is in [results/prior_data.md](results/prior_data.md).

## Conditions
Every run gets the same issue, environment, 60-turn limit and a line naming the task's directories. Only the artifacts differ:

| Condition | In the workspace and named in the prompt |
|---|---|
| N | nothing |
| S | `SPEC.md`: a spec of the code in the task's directories |
| T | `test_characterization*` tests of that code, all passing on the original code |
| ST | both |

The artifacts are written once per task by `scripts/make_artifacts.py`, in Claude Code sessions that never see the issue. Their writing cost is recorded, so the analysis can say how many tasks an artifact must serve before it pays for itself.

## Layout
| Path | Contents |
|---|---|
| `config.toml` | All experiment settings (frozen). |
| `prompts/` | `base.md` and one sentence block per condition (`N`, `S`, `T`, `ST`). The artifact sessions use `gen_spec.md`, `gen_tests.md` and `gen_tests_retry.md`. |
| `tasks/complex` | Link to `../characterisation-tests/tasks/complex`: the task list, the frozen dataset (**contains gold patches; the agent is denied access**) and the regression baselines. |
| `artifacts/<task>/spec/`, `artifacts/<task>/tests/` | Each task's artifact, with the session's prompt, transcript and `meta.json` (tokens, size, gate results). |
| `runs/<run-id>/` | Per task run: prompt, transcript, `meta.json`, patches, `grade.json`. |
| `scripts/` | `run.py` (task runs), `make_artifacts.py`, and `grade.py` and `regress.py`, unchanged from characterisation-tests. |
| `analysis/` | `reading.py` (what the agent read, from its transcript), `collect.py` (runs → `results/runs.csv`, artifacts → `results/artifacts.csv`), `prior_data.py`, `pilot.py`, `main.py`. |
| `results/` | Findings, CSVs and figures (`fig_ratios.png`, from `analysis/main.py`). |
| `article/` | The write-up, as published on the Unllock Lab site. |
| `~/tokeff-work/` | Temporary workspaces, deleted after each run. |

## Runbook
Set up the environment once, from this folder: `uv sync`.

From `scripts/`:
```bash
../.venv/bin/python make_artifacts.py --split pilot --dry-run         # 20 sessions: spec and tests for 10 tasks
../.venv/bin/python make_artifacts.py --split pilot --max-sessions 1  # one real session, to check everything
../.venv/bin/python make_artifacts.py --split pilot                   # the rest; resumable
../.venv/bin/python run.py --split pilot --dry-run                    # 80 runs
../.venv/bin/python run.py --split pilot --max-runs 1
../.venv/bin/python run.py --split pilot
../.venv/bin/python run.py --status
```
`run.py` refuses to start until every artifact its runs need exists. Both scripts stop at a Claude usage limit; run the same command again after the reset, and finished work is skipped. Grading uses the characterisation-tests suites and baselines, and suites take a lock so only one runs at a time.

The main run (142 artifact sessions, 852 runs) goes task by task through `main_chain.sh`. For each task, it writes the artifacts, then runs and grades the 12 runs, then deletes the image, so only one image (about 4 GB) is on disk at a time. At a usage limit it waits and retries. Start it as a user service:
```bash
systemd-run --user --unit=tokeff-main --working-directory=$PWD \
  systemd-inhibit --what=sleep:idle bash -c "./main_chain.sh >> ../logs/main.log 2>&1"
```
It is resumable: after a stop, start it again and finished work is skipped. Both scripts also take `--task <instance id>`.

**Headroom check** (follow-up, `prereg/headroom.md`): N without the directory line (`N0`), 213 runs on the main tasks, graded with SWE-bench only. Start it the same way with `--unit=tokeff-headroom` and `./headroom_chain.sh >> ../logs/headroom.log`, then compare with `analysis/headroom.py`.

## Analysis
Uses no Claude usage. From this folder:
```bash
.venv/bin/python analysis/prior_data.py   # characterisation-tests data: token composition, power
.venv/bin/python analysis/collect.py      # results/runs.csv and results/artifacts.csv
.venv/bin/python analysis/pilot.py        # pilot: the §5 contrasts (exploratory) and artifact use
.venv/bin/python analysis/main.py         # main run: the pre-registered tests (§5), then the exploratory outcomes
.venv/bin/python analysis/headroom.py     # headroom check: N0 (no directory line) against N
.venv/bin/python analysis/sensitivity.py  # post hoc checks added after publication
```
