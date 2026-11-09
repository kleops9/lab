# Pre-registration: characterization tests before changes in AI coding agents

Status: FROZEN on 2026-11-01, after the pilot and before any main-run data was collected. Everything that defines the study is fixed as of the git commit that sets this status: this document, `config.toml`, `prompts/`, `scripts/`, `tasks/complex/` (task list and regression baselines).
- `config.toml`: sha256 `59da443aa3ab56a4781e547d6df6fcf413ffe0676e5336da4f83ad244a294f65`
- `prompts/`: sha256 `782f8b2aa8de8187f7c4c22502cf773ff8748ca435f011d5efdf7dec0113a586` (`cd prompts && sha256sum $(ls | sort) | sha256sum`)

Any later change is reported as a deviation, with its date and reason.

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
- **Tasks.** The *complex* task set: 71 main tasks and 10 pilot tasks from SWE-bench Verified, picked by `scripts/select_complex_tasks.py` with the eligibility rules and seed in that script and in `config.toml` (`[sets.complex]`).
  - **Eligible tasks** are rated "1-4 hours" or ">4 hours", or rated "15 min – 1 hour" with a gold patch that changes at least 30 source lines or touches at least 2 source files.
  - **Repositories:** every Python repository in SWE-bench Verified except matplotlib (its images are too large for the study machine) and those with no eligible task (flask, requests), every version. Each task runs in its own SWE-bench environment image.
  - **Selection:** every eligible task is used.

  | Repository | Versions | Pilot | Main | Also run at *present* |
  |---|---|---|---|---|
  | django | 3.0–4.2 | 10 | 27 | 16 |
  | sympy | 1.0–1.10 | 0 | 15 | 7 |
  | sphinx | 3.1–7.2 | 0 | 9 | 2 |
  | astropy | 3.1–5.1 | 0 | 6 | 4 |
  | pytest | 5.1–7.2 | 0 | 5 | 1 |
  | xarray | 0.12–2022.06 | 0 | 3 | 3 |
  | pylint | 2.14–3.0 | 0 | 3 | 2 |
  | scikit-learn | 0.20–1.3 | 0 | 2 | 1 |
  | seaborn | 0.12 | 0 | 1 | 0 |
  | **Total** | | **10** | **71** | **36**, drawn at random across all main tasks |

  - **Why not the simple set:** the first-draft task set (`scripts/select_simple_tasks.py`: tasks rated under one hour, 1–2 changed files) gave no regressions in any condition in the pilot, so it cannot test H1 or H2 (§7).
  - **Why the pilot is all Django:** the pilot tasks were drawn before the other repositories were added. Their tasks are all in main.
  - **Why so many repositories:** the pilot's regressions clustered on 2 of 10 tasks, so the number of tasks matters more for power than repeats (§7). The set was first Django and sympy (42 main tasks), then extended to every eligible task.
  - Every selected task's gold patch must resolve under our grading pipeline. A task whose gold patch does not resolve, or whose regression baseline cannot be built, is dropped before the main run and listed here.
- **Agent isolation.**
  - The agent works on a copy of the repository whose git history is replaced by a single base commit, so the real fix can't be found in the history.
  - Commands run in a container with no network access.
  - The agent can't read the task files, other runs or the web.
- **Coverage levels.**
  - *Removed*: test modules (`tests.py`, `test*.py`) among the files modified by the task's reference test patch are deleted from the agent's working copy. Test support files in that patch (`tests/runtests.py`, a test app's `models.py`) are kept, so the remaining tests still run.
  - *Present*: the repository's tests are left as they are.
  - All 71 main tasks are run at *removed*. A random 36 of them are also run at *present*, under conditions A and B only.
- **Conditions.** Defined by the prompts in `prompts/`. Every run shares one Claude Code session and a total budget of 60 turns, except A′.
  - **A:** one call that fixes the issue.
  - **A′:** one call that explores and verifies thoroughly, with a turn limit of 23: B's mean total turns in the complex-set pilot (22.7 over 20 runs).
  - **B:** two phases with a harness gate between them.
    - *Phase 1:* the agent writes characterization tests only, with no source edits.
    - *Gate:* the harness undoes any phase-1 changes other than `test_characterization*.py` files and files inside new `test_characterization*` directories (for example a Django test app with its own models), then runs those tests on the unchanged code. If none exist or any fail, the agent gets the failure output once and a chance to fix the tests.
    - *Phase 2:* the agent makes the change and reruns its characterization tests.
  - **C:** like B, but phase 1 also writes `SPEC.md`, and phase 2 checks the spec's acceptance criteria.
- **Repeats.** 3 runs per cell: 71 × 4 × 3 = 852 runs at *removed* and 36 × 2 × 3 = 216 at *present*, 1,068 runs in total.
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
  | sympy | `bin/test` on the top-level subpackage of every source file the gold patch changes (for `sympy/physics`, the subpackage one level down), plus each removed test file outside those subpackages |
  | astropy | `pytest` on the subpackage of every source file the gold patch changes (for `astropy/io`, one level down), plus removed test files outside them |
  | sphinx, pytest, pylint, seaborn | the whole test suite with `pytest` |
  | xarray | 9 core test files (`test_dataset`, `test_dataarray`, `test_variable`, `test_merge`, `test_combine`, `test_concat`, `test_computation`, `test_indexing`, `test_groupby`) plus the removed test files |
  | scikit-learn | the test directories of every subpackage the gold patch or the removed tests touch |

  The pytest-based suites use SWE-bench's own command and log parser, and continue past test modules that fail to import (some old astropy test modules use `np.int`, which the images' numpy no longer has); such modules have no stable tests. Pytest's own suite runs with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`: the images' setuptools ships a pytest plugin that older pytest versions reject, which otherwise breaks every in-process pytest run once setuptools is imported (1,286 false failures on the original code of pytest-5787).

  Sympy results are keyed by file and test name, because sympy test names repeat across files. Each sympy test has a 60-second limit (`bin/test --timeout=60`); a test that exceeds it counts as not passing, so tests that slow on the original code are not stable.

  - **Environment:** every suite runs in a fresh, network-less container from the task image, with a UTF-8 locale and a 30-minute limit. Only one suite runs on the machine at a time. A suite that hits the time limit runs once more before its result counts.
  - **Baseline per task:** the suite runs twice on the original code and once with the gold patch. *Stable tests* are those that pass in all three runs, which excludes flaky tests and tests the real fix intentionally changes.
  - **A regression:** a stable test that
    1. fails with the agent's patch,
    2. fails again when the suite is rerun with the patch (Django: in reverse order, so test-order effects do not repeat), and
    3. passes when the suite is run on the original code at grading time. A test that fails there too broke because of the date or the environment, not the patch, and is recorded separately.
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
- **H2.** The B × coverage interaction term, estimated only on the 36 tasks run at both levels.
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
- **Complex-set pilot:** 10 tasks, conditions A, B and C, 2 runs each, at *removed*. The pilot tasks are excluded from the main sample.
  - **A:** the probe. It was run first to check that plain coding causes regressions on these tasks at all.
  - **B and C:** check gate fidelity on larger tasks and give B's mean turns.
- **What it sets.**
  - The A′ turn limit.
  - Usage per run, which gives the main-run schedule.
  - Final sample size: if the observed variance means the main design can't detect a 15-point difference in regression rate with 80% power, the task count is increased within the usage budget.
    - *As applied:* A's regression rate was 10%, so a 15-point drop is impossible. In a simulation with regressions on about 20% of tasks, 42 tasks × 3 runs had about 32% power to detect a halving (10% → 5%) and 70% for 10% → 2%. The task count was raised to every eligible task: about 65% and 95% at 71 tasks.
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
- **Complex-set probe** (2026-10-31): condition A on 10 larger Django tasks, 2 runs each.
  - **Regressions:** 2 of 20 runs (10%; 95% CI 1–32%). SWE-bench's PASS_TO_PASS check caught only one of them.
  - **Resolved:** 15 of 20.
  - **Variation:** outcomes differed between repeats on 4 of 10 tasks.
  - **Decision:** the main study moved to the complex set.
  - **Sympy:** added as a second repository for power and generality. Clustering of regressions by task makes more tasks worth more than more repeats.
- **The A′ turn limit** is re-derived from the complex-set pilot's B runs. The simple-set value of 17 turns does not carry over.
- **Complex-set pilot, B and C** (2026-10-31 to 11-01, 40 runs). Faults found and fixed before any main-run data:
  - **Removed level:** it deleted every file in the test patch, including `tests/runtests.py` for django-13344 (no Django test could run in that workspace) and test apps' `models.py` for 8 Django tasks. It now deletes only test modules.
  - **Gate:** it reverted the `models.py` and `__init__.py` of test apps the agent created under `tests/test_characterization_*/`. Files inside such a directory are now kept, and the B and C prompts say support files go there.
  - **Rerun:** the 22 runs these faults touched (B and C on django-11149, 13344, 14007, 16256 and 16315, and A on 13344) were rerun under the fixed harness. The old runs are archived and not analysed.
- **Regression suite changes** found while grading the pilot. Every complex-set run was regraded under the final version.
  - **v2:** UTF-8 locale. Under the images' ASCII default, Django 3.0's debug page crashed whenever an earlier test leaked `DEBUG=True`, which showed up as random failures. The Django confirmation rerun also moved to reverse order.
  - **v3:** the base control (condition 3 above). Django's `test_time02` depends on `now()` in America/Chicago and failed on the original code after US daylight saving ended on 2026-11-01. Django's date-filter tests also crash during the repeated hour (`AmbiguousTimeError`), and one run graded in that hour was graded again.
  - **One suite at a time:** suites running side by side pushed baselines past the time limit and wrecked one (2,753 spurious flaky tests).
  - **One retry on timeout:** the suites of django-12155 and 13195 hang now and then on the original code, in about half their runs.
- **Pilot result** under the final protocol and grading, 20 runs per condition:

  | | A | B | C |
  |---|---|---|---|
  | Resolved | 15 | 16 | 17 |
  | Runs with a regression (broader suite) | 2 | 2 | 1 |
  | Runs with a regression (SWE-bench) | 1 | 1 | 1 |
  | Gate passed on the first try | – | 20/20 | 20/20 |
  | Mean turns (SD) | 11.9 (6.4) | 22.7 (5.2) | 25.0 (5.3) |

  All 5 regressions are on django-13121 and 16263, and no regressing run resolved its task.
- **Task set extended** (2026-11-01). The pilot gave no sign of an effect, and its regressions clustered on 2 of 10 tasks. The main set was extended from 42 tasks (Django and sympy) to 71, adding every eligible task from the other Python repositories, each with its own fixed suite (§4). The pilot is unchanged.
- **Baselines for the main set** (2026-11-01). All 29 gold patches from the new repositories pass. Two faults were found and fixed before freezing:
  - **pytest:** pytest's own suite now runs with plugin autoload off (§4). Its first baselines had about 900 stable tests on the three pytest 5.x tasks; with the fix they have 2,098–2,217.
  - **sympy-16597:** its first baseline build timed out while other suites ran alongside it. Rebuilt on its own, it has 2,682 stable tests.
  - No task was dropped: all 71 main tasks have a baseline.

## Deviations after freezing
- **2026-11-02, grading of crashed test runs** (code fix, no change to the protocol). With one agent patch (django-10554 B r2, main run 98 of 1,068), Django's test runner crashed inside a FAIL_TO_PASS test, so SWE-bench reported no test results although the patch applied, and `grade.py` stopped the main run. Such a run now gets status `tests_crashed`: not resolved, and SWE-bench regression unknown (`None`), because the PASS_TO_PASS tests never ran. The primary regression outcome (the broader suite) is unaffected; for this run it found none in 11,752 stable tests.
- **2026-11-02, turn and token counts when a background task wakes the agent** (accounting fix, no change to the protocol). If the agent starts a background command and gives its final answer before it ends, Claude Code wakes the agent again when it finishes, and the call prints a second result event. Only the last one was recorded, so 2 runs (django-11138 A r1 and r2) were logged with 1 and 2 turns instead of 16 and 26. `run.py` now adds up all result events of a call, and `scripts/recount_turns.py` recounts runs from their transcripts; it is run once more over all runs before the analysis. These wake-ups can take a run past its turn limit, which matters only for A′ (23 turns); such runs are reported. (The recount over all 1,068 runs on 2026-11-09 found 12 runs with wake-ups, none of them over a limit; the A′ runs logged with more than 23 turns are explained by the 2026-11-09 entry on the unit of the A′ turn limit.)
- **2026-11-04, container smoke test** (harness fix, no change to the protocol). The pylint-8898 image prints a harmless startup warning on every Python call (a stale `distutils-precedence.pth` from setuptools; the gold check and baseline ran with it too). The harness's check that the agent's container works required the output to be exactly `ok`, so all 18 pylint-8898 runs stopped with `env_error` before the agent started, and their containers were left running. The check now looks only at the last line, and a failed check removes its container. The 18 runs used no agent turns; they run again after the rest of the main run, in the same environment as the other tasks.
- **2026-11-05, smoke test, second fix** (harness fix, no change to the protocol). The warning above goes to stderr, so it can come after `ok` instead of before it; on the retry, 1 of the 18 pylint-8898 runs failed the check again for that reason. The check now accepts an `ok` line anywhere in the output (and still requires exit code 0).
- **2026-11-05, Claude usage limit not recognized** (harness fix, no change to the protocol). Claude Code 2.1.301 reports the five-hour limit as "You've hit your session limit · resets 2am", which the harness's pattern for limit messages did not match. Instead of stopping at the limit, the main run logged the remaining runs as `crashed`, each within seconds of starting: 291 runs in the night of 2026-11-04 to 05. Every one of them shows the limit error (HTTP 429, `usage_limit_reached`) in its transcript, and in all 291 the limit came before the agent's first turn (one earlier attempt had reached 12 turns before the limit; its retry then failed the same way). None is analysed; all are run again from scratch. Limit stops are now recognized by Claude Code's error code as well as by a broader pattern, and a watcher restarts the main run after each reset. No finished run was affected: no transcript of a run with status `done` contains the limit error.
- **2026-11-09, unit of the A′ turn limit** (finding after the main run; no change to the data or the analysis). Claude Code's `--max-turns` counts model replies, while the `num_turns` it reports, which the pilot used for B's mean of 22.7, counts tool round trips (in 207 of 213 A′ runs it equals tool calls + 1). A reply can hold several tool calls, so the A′ limit was looser than intended: matched in the unit Claude Code enforces, B's pilot mean was 14.9 replies, not 23. The limit was enforced as configured: no A′ run made more than 23 replies, and 3 of 213 hit the limit (17 are logged with more than 23 `num_turns`). A′ used less effort than B in both units (main run means: A′ 13.8 turns and 10.2 replies; B 21.8 and 15.1), so it was not held below B's budget, and the looser limit can only favour A′ in the B − A′ contrast. Effort is reported in both units.
- **2026-11-09, analysis as carried out** (decisions made after the main run, with the data in hand; listed so readers can tell them from the plan).
  - *Model fitting.* statsmodels has no frequentist mixed logistic model, so the pre-registered `outcome ~ condition * coverage + (1 | task)` is fitted by maximum likelihood with adaptive Gauss–Hermite quadrature (30 nodes) in `analysis/glmm.py`, checked in `analysis/test_glmm.py` against simulated data, ordinary logistic regression and brute-force integration. At *present* only A and B were run, so the estimable interaction is B × present.
  - *Sensitivity analyses added.* The task SD of the regression model is very large (16.5 on the logit scale): 6 of the 15 tasks with any regression regress in every run of every condition, and only 9 tasks vary within the task. Wald tests can be unreliable there, so the H1 contrasts are also tested by likelihood ratio and by a within-task (conditional) logistic regression. All three agree.
  - *H2.* At *present* only 3 tasks regress, each in every run under both A and B, so the B × coverage interaction has no within-task information and is not estimable with useful precision (odds-ratio 95% CI 0.002 to 8,700). It is reported as such, not as evidence either way.
  - *H3.* The plan does not name the coverage level for non-inferiority. *Removed* (all 71 tasks) is taken as the primary reading; *present* is reported too. The difference is the population-averaged one from the success model, with a delta-method one-sided 95% bound.
  - *Regressed-test counts.* In 7 Django runs (django-11087 C r1, and 6 runs of django-11885) the parallel test runner crashed in the confirming pass, pickling a test error caused by the patch, so later tests went unreported and counted as failing. Their regression outcome stands (a test did error, and the suite passed on the original code); their count of regressed tests is set to missing. Without this, django-11087 C r1 alone would add 6,934 regressed tests.
  - *Per-protocol analysis.* Every B and C run passed the gate, at the latest after the retry, so the exploratory per-protocol comparison is identical to the confirmatory one.
  - *Not yet done:* the blind review.
- **2026-11-09, blind-review details** (fixed before any scoring; the plan left them open). The sample is drawn from successful runs at *removed*, the only level with all four conditions, with seed 20261109 (`review/build_packets.py`). Each packet shows the issue, the graded source patch, and the original code within 25 lines of each change, fetched from GitHub at the task's base commit, so that consistency with the surrounding code can be judged. No added line of any sampled patch mentions characterization tests or a spec. The Claude reviewer (`claude-sonnet-5-5`, the agents' model) scores each packet in its own fresh call with no tools, using `review/rubric.md` and structured output, rather than all 80 in one session, so that scores of one patch cannot influence another. No key file is written; the analysis re-derives it from the seed after scoring.
- **2026-11-09, code metrics** (definitions fixed after the main run; the plan names the metrics but not how they are computed). `analysis/code_metrics.py` applies each graded patch to the original files, fetched from GitHub at the task's base commit, checking every context and removed line; all 1,068 applied exactly. *Complexity change*: total radon cyclomatic complexity of the patched `.py` files minus that of the originals. *Duplicated lines added*: added lines that are substantive (at least 12 characters after stripping, not a comment, not only brackets or a bare keyword) and occur identically at least once more in the patched file. Both are exploratory and are compared within tasks with a linear mixed model.

- **2026-11-09, blind review without the author's scores** (change to §6, decided by the author after the Claude reviewer had scored all 80 packets and before any unblinding). The author's scoring of 40 packets was dropped, so no agreement (weighted κ) is reported, and the review rests on the Claude reviewer alone. Its scores are then unblinded and compared across conditions with a Kruskal–Wallis test per criterion and for the total (`analysis/review_stats.py`). The review is exploratory. Its only reviewer belongs to the model family that wrote the patches, and nobody checked it against a human reviewer.
