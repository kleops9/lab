# Pre-registration: characterization tests before changes in AI coding agents

Status: DRAFT. Freeze after the pilot, before any main-run data is collected. Record the date and the hash of `config.toml` and `prompts/` here when frozen.

## 1. Question
Does asking an AI coding agent to write characterization tests before changing code reduce regressions in code with weak test coverage, and at what cost in task success and agent effort?

## 2. Hypotheses
- **H1.** Condition B (characterization tests first) causes fewer regressions than condition A (code only) and condition A′ (compute-matched control) when the module's existing tests are removed.
- **H2.** B's reduction in regressions compared with A is larger when tests are removed than when they are present (condition × coverage interaction).
- **H3.** B does not lower task success compared with A by more than 5 percentage points (non-inferiority).
- **Exploratory, not confirmatory.**
  - C (spec + characterization tests) compared with B, on every outcome.
  - Agent effort (turns, tokens) by condition.
  - Change size and maintainability metrics.
  - Blind review scores.

## 3. Design
- **Tasks.** 40 main tasks and 5 pilot tasks from SWE-bench Verified, picked by `scripts/select_simple_tasks.py` with the eligibility rules and seed in that script and in `config.toml`. There is one version per repository:

  | Repository | Pilot | Main | Also run at *present* |
  |---|---|---|---|
  | django 3.2 | 3 | 19 | 10 |
  | xarray 0.12 | 1 | 11 | 5 |
  | scikit-learn 0.22 | 1 | 10 | 5 |

  matplotlib was excluded because its images are very large. Every selected task's gold patch resolves under our grading pipeline.
- **Agent isolation.**
  - The agent works on a copy of the repository whose git history is replaced by a single base commit, so the real fix can't be found in the history.
  - Commands run in a container with no network access.
  - The agent can't read the task files, other runs or the web.
- **Coverage levels.**
  - *Removed*: test files modified by the task's reference test patch are deleted from the agent's working copy.
  - *Present*: the repository's tests are left as they are.
  - All 40 tasks are run at *removed*. A random 20 of them are also run at *present*, under conditions A and B only.
- **Conditions.** Defined by the prompts in `prompts/`. Every run shares one Claude Code session and a total budget of 60 turns, except A′.
  - **A:** one call that fixes the issue.
  - **A′:** one call that explores and verifies thoroughly, with a turn limit equal to B's mean total turns in the pilot.
  - **B:** two phases with a harness gate between them.
    - *Phase 1:* the agent writes characterization tests only, with no source edits.
    - *Gate:* the harness undoes any phase-1 changes other than `test_characterization*` files, then runs those tests on the unchanged code. If none exist or any fail, the agent gets the failure output once and a chance to fix the tests.
    - *Phase 2:* the agent makes the change and reruns its characterization tests.
  - **C:** like B, but phase 1 also writes `SPEC.md`, and phase 2 checks the spec's acceptance criteria.
- **Repeats.** 3 runs per cell, about 600 runs in total.
- **Agent.** Claude Code at one fixed version, with one fixed model, run in headless mode. Tool permissions allow file reads and edits in the workspace and `./t` (commands run inside the task container) only.
- **Run order.** Grouped by environment image for disk reasons. Within an image, the order of conditions and repeats is randomized with the fixed seed.

## 4. Outcomes
The agent never sees the evaluation tests.
- **What gets graded.** Only the agent's changes to non-test source files. `SPEC.md`, `test_characterization*` files and edits to test files are kept for analysis but left out of the graded patch.

- **Task success** (primary, for H3): all of SWE-bench's FAIL_TO_PASS tests pass.
- **Regression** (primary, for H1 and H2): measured with a broader hidden suite (`scripts/regress.py`), fixed per repository:

  | Repository | Suite |
  |---|---|
  | django | the whole Django test suite |
  | xarray | `xarray/tests` |
  | scikit-learn | the `tests/` directory of every subpackage touched by the gold patch or by the removed test files |

  - **Baseline per task:** the suite runs twice on the original code and once with the gold patch. *Stable tests* are those that pass in all three runs, which excludes flaky tests and tests the real fix intentionally changes.
  - **A regression:** a stable test that fails with the agent's patch, and fails again when the suite is rerun.
  - **Secondary outcome:** the number of regressed tests.
- **SWE-bench PASS_TO_PASS regression** (secondary): at least one hidden PASS_TO_PASS test fails. This only covers the test files in the task's reference test patch, so breakage elsewhere in the module goes unseen. The pilot found none.
- **Protocol fidelity** (B and C only).
  - **Recorded:** whether the gate passed on the first try and after the retry, which phase-1 files the harness reverted, and whether the agent's characterization tests pass on the final code and on the original source.
  - **Fidelity rate:** the share of runs that pass the gate, so their phase-1 characterization tests exist and pass on the original code. This is reported per condition, separately for a pass on the first try and a pass after the retry.
  - **Final tests are not a fidelity measure.** Phase 2 may update a characterization test when the fix intentionally changes the behaviour it pins, so the final tests can fail on the original code by design. Whether they pass on the original and on the final code is still recorded.
  - **Phase-1 tests are saved** as they stood at the gate, for later analysis.
  - **Confirmatory analysis:** counts every run in its assigned condition, whether or not it followed the method.
  - **Exploratory analysis:** repeats the comparison using only the B and C runs that followed it.
- **Turn limit.** A run that hits the turn limit is graded on whatever it changed. The share of runs that hit the limit is reported per condition.
- **Secondary.**
  - Lines changed and files touched in source code.
  - Change in cyclomatic complexity (radon).
  - Duplicated lines added.
  - Turns and tokens, from Claude Code's JSON output.
  - Blind review score (§6).

## 5. Analysis
- **Model.** Mixed-effects logistic regression, `outcome ~ condition * coverage + (1 | task)`, fitted separately for regression and for success. The task is the unit of analysis, and repeated runs are nested within tasks.
- **H1.** Contrasts B − A and B − A′ at *removed*. Holm correction across the two, α = 0.05.
- **H2.** The B × coverage interaction term, estimated only on the 20 tasks run at both levels.
- **H3.** One-sided 95% CI for the difference in success, B − A. B is non-inferior if the lower bound is above −5 percentage points.
- **Robustness.** Per-task paired comparison of regression rates, B against A, using a Wilcoxon signed-rank test.
- **Missing runs.** Runs that crash, or stop because Claude Code hit a usage limit, are re-run. They are not counted as failures. The number of re-runs is reported per condition.
- **Contamination.** All SWE-bench Verified tasks were created before the model's training cutoff. The reference fixes may therefore be in the training data. This is reported as a limitation. If budget allows, a later replication will use tasks created after the cutoff.

## 6. Blind review
- **Packets.** Patches get random IDs and are stripped of `SPEC.md`, `test_characterization*` files and any other clue to their condition.
- **Sample.** A stratified random sample of 80 patches, 20 per condition, drawn from runs where the task succeeded.
- **Rubric.** Each patch is scored 1–5 for correctness of intent, minimality, readability, and consistency with the surrounding code.
- **Reviewers.**
  - A fresh Claude session scores all 80 patches.
  - The author scores a random 40 of them.
  - Agreement is reported as weighted Cohen's κ.
- **Limitations.** The Claude reviewer is the same model family that wrote the patches, so it may favour them. The author designed the study, so they are blind to condition but not independent.

## 7. Pilot (excluded from confirmatory analysis)
- 5 tasks × 4 conditions × 2 runs, at *removed*. The pilot tasks are excluded from the main sample.
- **What it sets.**
  - The A′ turn limit.
  - Usage per run, which gives the main-run schedule.
  - Final sample size: if the observed variance means the main design can't detect a 15-point difference in regression rate with 80% power, the task count is increased within the usage budget.
- **What it does not change.** Hypotheses stay as written above.

### Pilot history (deviations from the first draft)
- **Pilot 1** (2026-10-30, 40 runs) followed the first draft's design.
  - **Results:** the same 8/10 tasks were resolved in every condition, with 0 SWE-bench regressions in 40 runs.
  - **Fidelity:** only 7 of 20 B and C runs wrote tests that pass on the original code. The rest wrote tests for the new behaviour.
- **Changes made because of pilot 1,** before any main-run data:
  - The primary regression outcome moved to the broader suite above.
  - B and C became the two-phase, harness-gated protocol above.
- **Pilot 2** reruns B and C on the same 5 pilot tasks under the new protocol. Pilot 1's A and A′ runs are kept and graded again with the broader suite. The A′ turn limit comes from pilot 2's B runs.
- Pilot 1's B and C runs are archived in `runs_pilot1/` and are not analysed.
- **Pilot 2 result** (2026-10-30): every B and C run passed the gate on the first try. But across all 40 runs, no condition caused a single regression on either measure, and each task got the same result in every condition. On tasks this small, H1 and H2 cannot be tested. See `results/pilot_findings.md`.
- **Complex task set** (under evaluation): `scripts/select_complex_tasks.py` selects 37 larger Django tasks, of which 10 form a probe run with condition A only. If plain coding causes regressions on them, the main study moves to this set and §3 is rewritten for it before freezing. If not, the study is reframed around cost and success.
