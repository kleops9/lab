# chartests-lab

This experiment tests whether asking an AI coding agent to write characterization tests before changing code reduces regressions in code with weak test coverage. The design, hypotheses and analysis plan are in [prereg/preregistration.md](prereg/preregistration.md).

## Layout
| Path | Contents |
|---|---|
| `config.toml` | All experiment settings. Freeze before the main run. |
| `prompts/` | `base.md` plus one method block per condition (A, A′, B, C). |
| `tasks/selected.jsonl` | Chosen tasks, written by `scripts/select_tasks.py`. |
| `tasks/dataset.jsonl` | Frozen SWE-bench rows. **Contains gold patches; the agent is denied access.** |
| `runs/<run-id>/` | Per run: prompt, transcript, `meta.json`, patches, `grade.json`. |
| `logs/run_evaluation/` | SWE-bench harness logs. |
| `~/chartests-work/` | Temporary workspace for the current run, deleted afterwards. |

## How a run works
1. The task's `/testbed` folder is copied out of its SWE-bench image.
2. At the *removed* level, the touched module's test files are deleted.
3. Git history is replaced with a single `base` commit.
4. A container starts with no network access and the workspace mounted. `./t <cmd>` runs commands inside it as your user.
5. `claude-code -p` runs in the workspace. It may only read and edit workspace files and call `./t`.
6. Patches are extracted. Only non-test source changes are graded, using SWE-bench's hidden FAIL_TO_PASS and PASS_TO_PASS tests.

## Runbook
```bash
cd scripts
../.venv/bin/python run.py --split pilot --dry-run      # see the plan
../.venv/bin/python run.py --split pilot --max-runs 1   # one real run, to check everything
../.venv/bin/python run.py --split pilot                # the rest; resumable
../.venv/bin/python run.py --status
```
When Claude's usage limit is reached, the script stops. Run the same command again after the limit resets; finished runs are skipped.

Other commands:
- `grade.py` re-grades any finished runs that are missing a grade.
- `grade.py --gold --split main` checks the main tasks' environments before the main run.
