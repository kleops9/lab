# chartests-lab

This experiment tests whether asking an AI coding agent to write characterization tests before changing code reduces regressions in code with weak test coverage. The design, hypotheses and analysis plan are in [prereg/preregistration.md](prereg/preregistration.md).

## Layout
| Path | Contents |
|---|---|
| `config.toml` | All experiment settings. Freeze before the main run. |
| `prompts/` | `base.md` plus one method block per condition (A, A′, B, C). |
| `tasks/<set>/selected.jsonl` | Chosen tasks for a task set, written by `scripts/select_<set>_tasks.py`. |
| `tasks/<set>/dataset.jsonl` | Frozen SWE-bench rows. **Contains gold patches; the agent is denied access.** |
| `tasks/<set>/baselines/` | Broader-suite regression baselines, one per task. |
| `runs/<run-id>/` | Simple set, per run: prompt, transcript, `meta.json`, patches, `grade.json`. |
| `runs_complex/<run-id>/` | The same for the complex set. |
| `analysis/` | The statistical analysis: `collect.py` (run folders → `results/runs.csv`), `glmm.py` (mixed logistic model) with its tests, `stats.py`, and `analysis.ipynb`, built by `make_notebook.py`. |
| `results/` | Written-up findings (`pilot_findings.md`, `main_findings.md`), `runs.csv` (one row per main run) and figures. |
| `logs/run_evaluation/` | SWE-bench harness logs. |
| `~/chartests-work/` | Temporary workspace for the current run, deleted afterwards. |

## How a run works
1. The task's `/testbed` folder is copied out of its SWE-bench image.
2. At the *removed* level, the touched module's test files are deleted.
3. Git history is replaced with a single `base` commit.
4. A container starts with no network access and the workspace mounted. `./t <cmd>` runs commands inside it as your user.
5. `claude-code -p` runs in the workspace. It may only read and edit workspace files and call `./t`.
6. Patches are extracted. Only non-test source changes are graded, using SWE-bench's hidden FAIL_TO_PASS and PASS_TO_PASS tests.

## Task sets
- **`simple`:** tasks rated under one hour with 1–2 changed files, from django 3.2, xarray 0.12 and scikit-learn 0.22. Pilots 1 and 2 ran on it, and gave no regressions in any condition ([results/pilot_findings.md](results/pilot_findings.md)).
- **`complex`:** tasks from django, sympy, astropy, sphinx, pytest, pylint, xarray, scikit-learn and seaborn (every version) rated an hour or more, or rated "15 min – 1 hour" with a large or multi-file gold patch. Matplotlib is left out because its images are very large. The main study uses this set: 71 tasks ([prereg/preregistration.md](prereg/preregistration.md)). Its pilot is 10 other Django tasks: condition A first, as a probe of whether plain coding causes regressions here at all, then B and C.

`config.toml` sets the active set with `task_set`. To use another set for one command, prefix it with `TASK_SET=<set>`, for example `TASK_SET=complex ../.venv/bin/python run.py --status`.

## Runbook
```bash
cd scripts
../.venv/bin/python run.py --split pilot --dry-run      # see the plan
../.venv/bin/python run.py --split pilot --max-runs 1   # one real run, to check everything
../.venv/bin/python run.py --split pilot                # the rest; resumable
../.venv/bin/python run.py --status
```
For the main run, start it as a user service so it survives closing the terminal or the editor, and keep the machine awake:
```bash
systemd-run --user --unit=mainrun --working-directory=$PWD \
  systemd-inhibit --what=sleep:idle bash -c "../.venv/bin/python run.py --split main --remove-images >> ../logs/main.log 2>&1"
systemctl --user status mainrun; tail -f ../logs/main.log
```
Regression suites take a lock (`~/chartests-work/suite.lock`), so only one runs at a time even if several commands run.

When Claude's usage limit is reached, the script stops. Run the same command again after the limit resets; finished runs are skipped.

Other commands:
- `grade.py` re-grades any finished runs that are missing a grade.
- `grade.py --gold --split main` checks the main tasks' environments before the main run.
- `grade.py --baselines --split main` builds the broader-suite regression baselines. It uses no Claude usage.

## Analysis
Uses no Claude usage. From the repo root:
```bash
TASK_SET=complex .venv/bin/python analysis/collect.py   # results/runs.csv and results/reruns.csv
.venv/bin/python analysis/test_glmm.py                  # checks the mixed-model implementation
.venv/bin/python analysis/make_notebook.py              # writes and runs analysis/analysis.ipynb
```

## Blind review
Packets are in `review/packets/` (built by `review/build_packets.py`), and the rubric is in `review/rubric.md`. Run IDs are never written down; the analysis re-derives them from the seed, so reviewers stay blind as long as they don't run `key()`.
```bash
.venv/bin/python review/run_claude_review.py --limit 1   # Claude reviewer: one packet first (uses Claude usage)
.venv/bin/python review/run_claude_review.py             # the other 79; resumable, stops at usage limits
```
The plan also had the author score the 40 packets in `review/author_ids.txt` (`review/scores_author.csv`). That scoring was dropped (see the 2026-11-09 deviation in the pre-registration), so the results rest on the Claude reviewer alone. `analysis/make_notebook.py` reports agreement only if `review/scores_author.csv` has scores.
