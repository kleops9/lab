# Pilot findings (2026-10-30 to 2026-11-01)

On simple tasks the condition made no difference to the outcome. All four conditions solved the same 4 of 5 tasks and failed the same 1. Both runs of every task gave the same result. No run broke an existing test, under either regression measure. Characterization tests added cost: about 2.8× the turns and 3.7× the output tokens of plain coding.

The tasks were too easy for regressions to occur at all, so they cannot show whether characterization tests prevent regressions.

## Setup

- **Tasks:** 5 pilot tasks from SWE-bench Verified. All are single-file fixes rated "<15 min" or "15 min – 1 hour", with gold patches of 2–44 changed lines.
- **Coverage:** *removed*. The tests touched by each task's reference test patch were deleted from the agent's copy.
- **Agent:** Claude Code 2.1.301 with `claude-sonnet-5-5`, run headless. It had no network access and no git history.
- **Conditions:** 4 conditions × 2 runs per task gives 40 runs.
  - A: fix the issue.
  - A′: explore and verify thoroughly, with no turn limit set yet.
  - B: write characterization tests, pass a harness gate, then make the change.
  - C: like B, but the agent first writes a spec (`SPEC.md`).
- **Which runs are from which pilot:**
  - A and A′ are from pilot 1.
  - B and C are from pilot 2, which used the gated protocol.
  - All 40 runs were graded with both regression measures.
- **Regression measures:**
  - *SWE-bench*: a hidden PASS_TO_PASS test fails.
  - *Broader suite*: a test from a wider fixed suite that passed reliably on the original code fails with the agent's patch, and fails again on a rerun. A test counts as reliable if it passed twice on the original code and once with the gold patch. The suite is:
    - django: the full suite, about 12,800–13,000 reliable tests.
    - xarray: core test files, 2,427 reliable tests.
    - scikit-learn: tests for the touched subpackage, 173 reliable tests.
    - No flaky tests were found in any baseline.

| Task | Difficulty | Gold lines changed | Hidden tests (F2P / P2P) |
|---|---|---|---|
| django-13346 | 15 min – 1 h | 25 | 2 / 65 |
| django-13513 | 15 min – 1 h | 44 | 1 / 83 |
| django-13820 | 15 min – 1 h | 14 | 1 / 24 |
| xarray-4094 | <15 min | 2 | 1 / 862 |
| scikit-learn-15100 | 15 min – 1 h | 9 | 1 / 93 |

## Results by condition

| | A | A′ | B | C |
|---|---|---|---|---|
| Runs | 10 | 10 | 10 | 10 |
| Resolved | 8 | 8 | 8 | 8 |
| Regressions (SWE-bench) | 0 | 0 | 0 | 0 |
| Regressions (broader suite) | 0 | 0 | 0 | 0 |
| Empty patch | 1 | 2 | 2 | 2 |
| Passed the gate on the first try | – | – | 10/10 | 10/10 |
| Mean turns (SD) | 6.1 (3.8) | 9.2 (3.4) | 17.0 (4.0) | 18.1 (5.5) |
| Max turns | 14 | 14 | 23 | 25 |
| Output tokens, total | 14,782 | 20,379 | 55,424 | 64,815 |
| Notional API cost, total | $0.46 | $0.60 | $2.04 | $2.37 |
| Mean agent wall time | 26 s | 38 s | 75 s | 81 s |

## Results by task

Turns for run 1 / run 2, and tasks resolved out of 2 runs.

| Task | A | A′ | B | C |
|---|---|---|---|---|
| django-13346 | 9/10, 2/2 | 14/12, 2/2 | 23/18, 2/2 | 25/19, 2/2 |
| django-13513 | 14/7, 0/2 | 13/7, 0/2 | 19/20, 0/2 | 19/25, 0/2 |
| django-13820 | 3/3, 2/2 | 7/7, 2/2 | 20/15, 2/2 | 20/20, 2/2 |
| xarray-4094 | 5/4, 2/2 | 11/11, 2/2 | 18/15, 2/2 | 16/19, 2/2 |
| scikit-learn-15100 | 3/3, 2/2 | 6/4, 2/2 | 12/10, 2/2 | 9/9, 2/2 |

## Findings

1. **Outcomes on simple tasks are fixed by the task, not the method.**
   - Each task got the same result in every condition and every repeat:
     - Four tasks were always resolved.
     - django-13513 was never resolved. In 7 of its 8 runs the agent left the code unchanged, and in the eighth its patch failed the hidden tests.
   - The variance between conditions in this sample is zero for both success and regressions.
2. **No regressions happened at all.**
   - The count was 0 in 40 runs, including 33 non-empty patches checked against suites of up to about 13,000 tests.
   - On tasks this small, plain coding (A) does not break existing behaviour. That leaves nothing for characterization tests to prevent.
   - With 0 regressions in 20 A and A′ runs, the 95% upper bound on their regression rate is about 15% per run.
3. **The cost is real and consistent.**
   - **Turns:** B used 2.8× A's turns, and C used 3.0×.
   - **Output tokens:** B used 3.7× A's tokens, and C used 4.4×.
   - **Within the gated runs:** phase 1 (writing the tests) took about 60% of B's and C's turns.
4. **The gate gets the protocol followed.**
   - All 20 B and C runs wrote characterization tests that passed on the unchanged code at the first try. No retries were needed and no phase-1 source edits had to be reverted.
   - Pilot 1, without the gate, managed 7 of 20.
5. **There was no leakage.** No run accessed anything outside its workspace. Two runs were flagged for `../` paths, which turned out to stay inside the repository. The check was fixed to flag only paths that leave it.

## What this means for the main study

As currently designed, the main study uses 40 tasks with the same easy-difficulty filter. It would very likely give a null result for H1 and H2: B cannot show fewer regressions than A when A produces none. H3 (B does not lower success) would pass trivially.

On simple tasks the honest conclusion is: *characterization tests cost about 3× the effort and change nothing.* That is a valid finding, but it does not test the claim the study is about.

To test that claim, the main study needs tasks large enough that a coding agent sometimes breaks existing behaviour. SWE-bench Verified has 45 tasks rated over 1 hour:

| Repository | Tasks | Versions |
|---|---|---|
| django | 22 | 7 |
| sympy | 7 | 4 |
| sphinx | 5 | 5 |
| astropy | 3 | 2 |
| pytest | 3 | 3 |
| xarray | 2 | 2 |
| pylint | 2 | 2 |
| scikit-learn | 1 | 1 |

- **Patch size:** the median gold patch is 37 changed lines, and 25 of the 45 touch more than one file.
- **Second pool:** another 58 "15 min – 1 hour" tasks have a gold patch of 30 or more lines or touch several files. 23 are Django and 11 are sympy.

**Proposed next step:**
1. Select about 10 harder tasks, mostly Django so the existing full-suite regression measure can be reused.
2. Build their baselines.
3. Run condition A only, about 20 runs.
4. Decide the main study's task set from A's regression rate. If A still produces no regressions, reframe the study around cost and success.

## Complex-set probe (2026-10-31)

The probe tested whether plain coding causes regressions on larger tasks. It ran condition A only, twice each on 10 tasks, 20 runs in all.

- **Tasks:** picked by `scripts/select_complex_tasks.py` from Django 3.0–4.2. Each is rated "1-4 hours", or rated "15 min – 1 hour" with a gold patch of 30+ lines or several source files.
- **Setup:** the same as the simple pilots.
- **Regression measure:** the broader suite was the full Django suite, about 11,600–14,000 stable tests per task.
- **Baselines:** all 10 gold patches resolve under our grading.

| Task | Version | Kind | Gold lines | Source files | Turns (r1/r2) | Resolved | Empty patch | Regressed tests (r1/r2) |
|---|---|---|---|---|---|---|---|---|
| django-11149 | 3.0 | large | 56 | 1 | 4/5 | 1/2 | 1 | 0/0 |
| django-13121 | 3.2 | large | 70 | 4 | 9/16 | 1/2 | 0 | **4**/0 |
| django-13128 | 3.2 | hard | 43 | 1 | 6/4 | 1/2 | 1 | 0/0 |
| django-13344 | 3.2 | hard | 32 | 3 | 16/28 | 2/2 | 0 | 0/0 |
| django-14007 | 4.0 | hard | 21 | 1 | 7/9 | 2/2 | 0 | 0/0 |
| django-15268 | 4.1 | hard | 13 | 1 | 9/7 | 2/2 | 0 | 0/0 |
| django-16032 | 4.2 | large | 11 | 2 | 11/18 | 2/2 | 0 | 0/0 |
| django-16256 | 4.2 | large | 55 | 2 | 17/15 | 2/2 | 0 | 0/0 |
| django-16263 | 4.2 | hard | 93 | 4 | 18/6 | 0/2 | 0 | 0/**1** |
| django-16315 | 4.2 | large | 13 | 2 | 14/14 | 2/2 | 0 | 0/0 |

### Totals

| | Simple set, A (pilot 1) | Complex set, A (probe) |
|---|---|---|
| Runs | 10 | 20 |
| Resolved | 8 (80%) | 15 (75%) |
| Runs with a regression, broader suite | 0 | 2 (10%; 95% CI 1–32%) |
| Runs with a regression, SWE-bench | 0 | 1 |
| Tasks with different outcomes across the two runs | 0 of 5 | 4 of 10 |
| Mean turns (SD) | 6.1 (3.8) | 11.7 (6.2) |
| Output tokens per run | 1,478 | 3,140 |

### Findings

1. **Plain coding causes regressions on the complex set.**
   - **django-13121 r1:** a 4-file change to duration expressions broke 4 existing tests in `expressions.tests.FTimeDeltaTests`.
   - **django-16263 r2:** the agent's change to `Query.get_count()` dropped annotations that it took to be unused. That broke `expressions_window.tests.WindowFunctionTests.test_filter_count`.
   - **Both are real breakage:** the failing tests failed again on the rerun.
   - **Both runs also failed to resolve their task.**
   - Characterization tests are meant to prevent exactly this kind of breakage, of existing behaviour the agent did not mean to change.
2. **The broader suite is necessary.**
   - SWE-bench's PASS_TO_PASS check missed the django-16263 regression, because the broken test lives outside the task's test files.
   - The rerun step removed 7 flaky failures in one django-11149 run, which would otherwise have counted as a regression. They later turned out to come from the containers' ASCII locale (see the B and C pilot below).
3. **The complex tasks are not at the ceiling.**
   - Outcomes differ between repeats of the same task in 4 of 10 tasks, against 0 of 5 on the simple set. That gives a method something to change.
   - Effort per run is about twice the simple set's, and still small. All 20 runs used 63k output tokens in total.
4. **No suite hung during grading, and no agent touched anything outside its workspace.**
   - Before the probe, one baseline suite hung once on the original django-16315 code. That exposed host-side timeouts that never fired under snap Docker. Commit a11c20c moved the time limits inside the container.
   - The laptop suspended for 9.6 hours during django-16256 r2. The agent resumed afterwards and finished normally, but that run's wall time (34,589 s) is not meaningful.

### What this means for the main study

- **Move to the complex set.** H1 and H2 can only be tested where A sometimes causes regressions, and the probe shows the complex set does.
- **Power is the remaining question.**
  - With A's regression rate at about 10%, the planned 27 main tasks × 3 runs gives 81 runs per condition. That has roughly 60% power to detect a drop to 2% (two-proportion test, one-sided α = 0.025, ignoring clustering by task).
  - It has much less power for a smaller drop, such as from 10% to 5%.
  - Regressions came from only 2 of 10 tasks, so the clustering by task matters. More runs per cell helps less than more tasks.
  - The Django pool cannot grow much under the current rules. Adding a second repository, such as sympy, is the main way to add tasks.

## Complex-set pilot: B and C (2026-11-01)

B and C ran twice each on the 10 probe tasks, under the gated protocol. The A runs are the probe's.

**Under the final protocol and grading, characterization tests did not prevent any regression in the pilot.** B and C broke the same tests on the same two tasks as plain coding, at about the same rate. Their tests passed the gate every time and passed on their final code, but did not cover the behaviour that broke.

### Faults found and fixed before the main run
The first pass of the B/C pilot exposed harness and measurement faults. All were fixed, the affected runs were rerun or regraded, and everything below uses the final versions.
- **Removed level deleted support files.** It deleted every file in the test patch, including `tests/runtests.py` for django-13344, so no Django test could run there in any condition. It also deleted the test app's `models.py` on 4 pilot tasks. It now deletes only test modules (`tests.py`, `test*.py`).
- **The gate reverted Django test apps.** It undid the `models.py` and `__init__.py` of characterization test apps the agent created under `tests/test_characterization_*/`. That caused 3 of the 6 first-try gate failures; the 4 django-13344 failures came from the missing `runtests.py`. Files inside a `test_characterization*` directory are now kept, and the B and C prompts say support files go there.
- **Rerun:** the 22 runs these faults touched were rerun: B and C on django-11149, 13344, 14007, 16256 and 16315, and A on 13344. The old runs are kept in `runs_complex_superseded/` and are not analysed.
- **Regression suite fixes.** False "regressions" turned up in three ways:
  - *Locale:* under the images' ASCII locale, Django 3.0's debug page crashes when an earlier test leaks `DEBUG=True`. That produced the 7 "flaky" failures in the probe's django-11149 run. Suites now run under UTF-8, and the Django rerun runs in reverse order.
  - *The clock:* US daylight saving ended on 2026-11-01. Django's `test_time02` then failed on the original code, and its date-filter tests crashed during the repeated hour (`AmbiguousTimeError`). Confirmed failures are now also run on the original code at grading time, and one run graded during that hour was graded again.
  - *Machine load:* suites running side by side pushed two baselines past the time limit and wrecked a third. Only one suite now runs at a time, and a suite that times out runs once more. django-12155 and 13195 still hang now and then on the original code.

### Results

| | A | B | C |
|---|---|---|---|
| Runs | 20 | 20 | 20 |
| Resolved | 15 | 16 | 17 |
| Runs with a regression (broader suite) | 2 | 2 | 1 |
| Runs with a regression (SWE-bench) | 1 | 1 | 1 |
| Empty patch | 2 | 0 | 0 |
| Gate passed on the first try | – | 20/20 | 20/20 |
| Characterization tests pass on the final code | – | 20/20 | 20/20 |
| Mean turns (SD) | 11.9 (6.4) | 22.7 (5.2) | 25.0 (5.3) |
| Share of turns in phase 1 | – | 45% | 48% |
| Output tokens per run | 3,309 | 8,936 | 9,853 |
| Mean agent wall time | 38 s | 92 s | 104 s |

Turns for run 1 / run 2, tasks resolved out of 2 runs per condition, and regressed tests per run:

| Task | A turns | B turns | C turns | Resolved A/B/C | Regressed A | B | C |
|---|---|---|---|---|---|---|---|
| django-11149 | 4/5 | 25/14 | 32/27 | 1/2/2 | 0/0 | 0/0 | 0/0 |
| django-13121 | 9/16 | 20/16 | 26/20 | 1/1/2 | **4**/0 | 0/**4** | 0/0 |
| django-13128 | 6/4 | 27/22 | 19/21 | 1/2/2 | 0/0 | 0/0 | 0/0 |
| django-13344 | 25/24 | 26/27 | 25/22 | 2/2/2 | 0/0 | 0/0 | 0/0 |
| django-14007 | 7/9 | 26/22 | 22/23 | 2/2/2 | 0/0 | 0/0 | 0/0 |
| django-15268 | 9/7 | 15/16 | 18/20 | 2/2/2 | 0/0 | 0/0 | 0/0 |
| django-16032 | 11/18 | 24/21 | 27/25 | 2/2/2 | 0/0 | 0/0 | 0/0 |
| django-16256 | 17/15 | 32/18 | 39/32 | 2/1/1 | 0/0 | 0/0 | 0/0 |
| django-16263 | 18/6 | 19/30 | 23/21 | 0/0/0 | 0/**1** | 0/**1** | **1**/0 |
| django-16315 | 14/14 | 27/27 | 29/29 | 2/2/2 | 0/0 | 0/0 | 0/0 |

### Findings
1. **The gate works.** Under the fixed harness, every B and C run wrote characterization tests that passed on the original code at the first try, and no phase-1 source edits had to be reverted.
2. **Characterization tests covered the right area, but not the behaviour that broke.**
   - **django-13121 B r2** broke the same 4 `FTimeDeltaTests` as A r1. Its 7 characterization tests pinned duration arithmetic (field round trips, datetime ± duration, filters on duration expressions), but not the timedelta-with-datetime mixes that broke.
   - **django-16263 B r2** broke the same window-function `count()` test as A r2. **C r1** broke a subquery-annotation GROUP BY test. Their 21–23 characterization tests pinned `count()` with many kinds of annotation, but not window functions or subqueries used in GROUP BY.
   - In both tasks the agent's tests passed on its final code. A characterization test protects only the behaviour it pins.
3. **Regressions cluster by task.** All 5 regressions in 60 runs are on 2 of the 10 tasks, and no regressing run resolved its task.
4. **Gated runs cost about 2–3× plain coding:** 1.9× the turns for B and 2.1× for C, and 2.7× and 3.0× the output tokens.
5. **SWE-bench's PASS_TO_PASS check caught 3 of the 5 regressions.** The broader suite is still needed.
6. **No run touched anything outside its workspace.** Every earlier warning was an in-repository `cd tests && ../django` path.

### What this means for the main study
- **A′ turn limit:** 23, B's mean.
- **Power:** the pilot gives no sign of an effect, and regressions cluster by task. To detect anything but a large effect, the study needs more tasks. The main set was extended from 42 to 71 tasks with every eligible task from the other Python repositories in SWE-bench Verified (astropy, sphinx, pytest, pylint, xarray, scikit-learn, seaborn).
- **Simulated power** (regressions on about 20% of tasks, each regressing in half its runs, per-task Wilcoxon test):

  | Tasks × runs per cell | A 10% → B 5% | → 2% | → 0% |
  |---|---|---|---|
  | 40 × 3 | 0.32 | 0.70 | 0.85 |
  | 60 × 3 | 0.59 | 0.93 | 0.98 |
  | 80 × 3 | 0.74 | 0.98 | 1.00 |

- **A null result is now a plausible outcome.** It would still be informative: gated characterization tests are followed faithfully, cost about twice the effort, and may not stop the breakage that matters.

## Reproducing

- **Runs:**
  - The simple-set runs are in `runs/<task>__removed__<condition>__r<n>/`.
  - The complex-set pilot runs are in `runs_complex/`, and the runs replaced after the harness fixes are in `runs_complex_superseded/`.
  - Each run has `meta.json` and `grade.json`. All three directories are gitignored.
- **Regression baselines:** `tasks/simple/baselines/` and `tasks/complex/baselines/v2/`. Grading is suite v3 (`scripts/regress.py`).
- **Configuration:** `config.toml`. The A′ turn limit is 23.
