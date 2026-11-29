# lab

Experiments on AI coding agents. Each experiment has its own folder, with its own `pyproject.toml` and `.venv`. Run commands from inside that folder. token-efficiency also uses characterisation-tests' tasks, baselines and `analysis/glmm.py`, so keep the two folders side by side.

| Experiment | Status |
|---|---|
| [characterisation-tests](characterisation-tests/) | Done. Does writing characterization tests before changing code reduce regressions? Write-up: [article](characterisation-tests/article/characterization-tests-first.md), [findings](characterisation-tests/results/main_findings.md). |
| [token-efficiency](token-efficiency/) | Done. Do a spec or characterization tests written beforehand make the agent read less code and use fewer tokens? No: a spec left tokens unchanged and tests added 16%, with no less source read and no detectable change in success (for tests alone, a loss of slightly more than 5 points can't be excluded). Write-up: [article](token-efficiency/article/specs-and-tests-in-advance.md), [findings](token-efficiency/results/main_findings.md), [pilot](token-efficiency/results/pilot_findings.md); plan: [pre-registration](token-efficiency/prereg/preregistration.md). |

## Data
The task runs' own folders (`runs/`, `runs_complex/`) are not in the repository, because of their size. Their results are in each experiment's `results/runs.csv`. In the transcripts and the notebook, the path of the home folder was replaced by `~` before the repository was made public. Nothing else in them was changed.

## Licence
Copyright (c) 2026 Klearchos Douvantzis.
- **Code** (`scripts/`, `analysis/`, and the Python files in `review/`) and **prompts**: [MIT](LICENSE).
- **Articles, figures, pre-registrations, findings and other text, and result data** (`results/`, review scores, and session records): [CC BY 4.0](LICENSE-CC-BY-4.0.txt). Please credit Klearchos Douvantzis, Unllock Lab (https://unllock.com/lab/).
- **Code and texts of other projects**, including where they are quoted or built on in the tasks, review packets, artifacts and transcripts, are not covered by these licences and keep their own: see [third_party](third_party/).
