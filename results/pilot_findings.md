# Pilot findings (2026-10-30)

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

## Reproducing

- The runs are in `runs/<task>__removed__<condition>__r<n>/`, each with `meta.json` and `grade.json`. The `runs/` directory is gitignored.
- The regression baselines are in `tasks/baselines/`.
- Configuration: `config.toml` at commit 3c6486f. The A′ turn limit is now set to 17, B's mean.
