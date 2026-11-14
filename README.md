# lab

Experiments on AI coding agents. Each experiment is self-contained in its own folder, with its own `pyproject.toml` and `.venv`. Run commands from inside that folder.

| Experiment | Status |
|---|---|
| [characterisation-tests](characterisation-tests/) | Done. Does writing characterization tests before changing code reduce regressions? Write-up: [article](characterisation-tests/article/characterization-tests-first.md), [findings](characterisation-tests/results/main_findings.md). |
| [token-efficiency](token-efficiency/) | Done. Do a spec or characterization tests written beforehand make the agent read less code and use fewer tokens? No: a spec left tokens unchanged and tests added 16%, with no less source read and no loss of success. Write-up: [article](token-efficiency/article/specs-and-tests-in-advance.md), [findings](token-efficiency/results/main_findings.md), [pilot](token-efficiency/results/pilot_findings.md); plan: [pre-registration](token-efficiency/prereg/preregistration.md). |
