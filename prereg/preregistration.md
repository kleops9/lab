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
- **Tasks.** 40 main tasks and 5 pilot tasks from SWE-bench Verified, picked by `scripts/select_tasks.py` with the eligibility rules and seed in that script and in `config.toml`. There is one version per repository:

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
- **Conditions.** A, A′, B and C, defined by the prompts in `prompts/`. A′ runs with a turn limit equal to B's mean turns in the pilot.
- **Repeats.** 3 runs per cell, about 600 runs in total.
- **Agent.** Claude Code at one fixed version, with one fixed model, run in headless mode. Tool permissions allow file reads and edits in the workspace and `./t` (commands run inside the task container) only.
- **Run order.** Grouped by environment image for disk reasons. Within an image, the order of conditions and repeats is randomized with the fixed seed.

## 4. Outcomes
The agent never sees the evaluation tests.
- **What gets graded.** Only the agent's changes to non-test source files. `SPEC.md`, `tests_characterization/` and edits to test files are kept for analysis but left out of the graded patch.
- **Scope of the hidden tests.** SWE-bench runs only the test files touched by the task's reference test patch. At the *removed* level these are the same files that were deleted from the agent's copy. So "regression" means breaking the touched module's own tests, and a regression elsewhere in the code base can't be seen.

- **Task success** (primary, for H3): all FAIL_TO_PASS tests pass.
- **Regression** (primary, for H1 and H2): at least one hidden PASS_TO_PASS test fails. The number of failing tests is a secondary outcome.
- **Protocol fidelity** (B and C only). After each run, the agent's `test_characterization*` files are run against the final code and against the original source. A run follows the method if its characterization tests exist and pass on the original code.
  - The fidelity rate is reported per condition.
  - The confirmatory analysis counts every run in its assigned condition, whether or not it followed the method.
  - An exploratory analysis repeats the comparison using only the B and C runs that followed it.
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
- **Packets.** Patches get random IDs and are stripped of `SPEC.md`, characterization tests and any other clue to their condition.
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
- **What it does not change.** Hypotheses and outcome definitions stay as written above.
