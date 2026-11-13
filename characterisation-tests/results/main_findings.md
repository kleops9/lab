# Main-run findings (2026-11-02 to 2026-11-09)

Asking the agent to write characterization tests before changing code (B) did not measurably reduce regressions. At *removed*, B regressed in 13.1% of runs and plain coding (A) in 15.0%, a difference that is not significant (Holm-adjusted p = 0.41). B also did not beat the compute-matched control A′, which regressed less often still (11.7%). B did not cost task success: it was non-inferior to A (B − A = +3.4 points, one-sided 95% lower bound −0.7 points, margin −5). It roughly doubled the agent's turns and nearly tripled its output tokens.

The main reason is that regressions in this benchmark belong to the task, not to the agent's method. Only 15 of 71 tasks produced any regression, and 6 of those regressed in every run of every condition. Only 9 tasks varied between runs, which is too few to detect anything but a large effect.

Analysis: `analysis/analysis.ipynb`. Plan: `prereg/preregistration.md`, including the dated deviations.

## Setup

- **Tasks:** 71 SWE-bench Verified tasks from 9 Python repositories, all rated over one hour or larger than a small fix (`scripts/select_complex_tasks.py`).
- **Agent:** Claude Code 2.1.301 with `claude-sonnet-5-5`, headless, with no network access and no git history.
- **Conditions:**
  - A: fix the issue.
  - A′: explore and verify thoroughly, with a 23-reply limit set from B's pilot effort.
  - B: write characterization tests, pass a harness gate on the original code, then make the change.
  - C: like B, but the agent first writes a spec (`SPEC.md`).
- **Coverage:** *removed*, where the tests touched by the task's reference test patch are deleted from the agent's copy; and *present*, where the tests are left in place. *Removed* covers all 71 tasks × 4 conditions; *present* covers 36 random tasks × A and B.
- **Runs:** 3 repeats per cell, 1,068 runs in total. Every run finished; crashed runs and runs stopped by usage limits were re-run.
- **Regression:** a test from a broader fixed suite that passed reliably on the original code fails with the agent's patch, fails again on a rerun, and passes on the original code at grading time. The suites hold from 58 to 13,600 reliable tests per task.
- **Success:** all of SWE-bench's hidden FAIL_TO_PASS tests pass.

## Results by condition

| | A | A′ | B | C | A (present) | B (present) |
|---|---|---|---|---|---|---|
| Runs | 213 | 213 | 213 | 213 | 108 | 108 |
| Success | 54.0% | **65.3%** | 57.7% | 59.2% | 51.9% | 59.3% |
| Regression | 15.0% | 11.7% | 13.1% | **10.8%** | 8.3% | 8.3% |
| Tasks with any regression | 12 of 71 | 9 | 12 | 10 | 3 of 36 | 3 |
| Mean turns (`num_turns`) | 10.8 | 13.8 | 22.1 | 24.6 | 10.8 | 21.3 |
| Mean model replies | 7.9 | 10.2 | 15.4 | 16.3 | 7.9 | 14.4 |
| Mean output tokens | 2,640 | 3,630 | 7,490 | 8,970 | 2,660 | 7,140 |

## Confirmatory tests

| Hypothesis | Result |
|---|---|
| **H1:** B regresses less than A and A′ at *removed* | **Not supported.** B − A: odds ratio 0.43 (95% CI 0.12–1.57), Holm p = 0.41. B − A′: odds ratio 1.98, Holm p = 0.41. A likelihood-ratio test and a within-task logistic regression give the same answer. |
| **H2:** B helps more when tests are removed | **Not estimable.** At *present*, only 3 tasks regress, and each regresses in every run of both conditions, so the data carry no information on the interaction. |
| **H3:** B's success is no more than 5 points below A's | **Supported.** B − A = +3.4 points, with a one-sided 95% lower bound of −0.7. At *present*: +6.9, lower bound +1.0. |
| Robustness: per-task Wilcoxon, B against A | p = 0.19. Only 5 tasks differed at all (B lower on 4, higher on 1). |

## Where the regressions are

| Task | A | A′ | B | C |
|---|---|---|---|---|
| astropy-13398, django-14170, django-15503, pytest-5787, sympy-13091, sympy-16597 | 3/3 | 3/3 | 3/3 | 3/3 |
| django-11885 | 3 | 0 | 2 | 1 |
| django-15554 | 3 | 3 | 1 | 0 |
| sympy-22080 | 3 | 3 | 2 | 0 |
| sympy-14248 | 2 | 0 | 2 | 2 |
| pytest-6197 | 2 | 0 | 2 | 0 |
| django-15128 | 1 | 0 | 0 | 0 |
| sphinx-8551 | 0 | 1 | 1 | 0 |
| django-11087, sphinx-9229 | 0 | 0 | 0 | 1 |

On the 6 tasks that always regress, every condition breaks the same tests. Two examples: pytest-5787 always breaks `test_unserialization_failure`, which expects a RuntimeError that the agents' fixes no longer raise; astropy-13398 always misses a 1e-7 tolerance in `test_gcrs_altaz_bothroutes`. Characterization tests did not catch these breaks, or any others. In all 51 B and C runs at *removed* that caused a regression, the agent's own characterization tests passed on its final code (`char_pass_final` in `results/runs.csv`). So either the tests never pinned the behaviour that broke, or the agent judged the change intended and updated the test, as phase 2 allows.

## Exploratory results

These comparisons were not pre-registered as tests, and their p-values are not corrected for multiple comparisons.

- **Spec plus characterization tests (C)** had the fewest regressions. Within-task odds ratio against A: 0.15 (p = 0.007). Against B directly: 0.30 (p = 0.09).
- **The thorough-exploration prompt (A′)** solved the most tasks. Within-task odds ratio against A: 5.4 (p < 0.001); against B: 3.2 (p = 0.003). Its regressions were also lower than A's (odds ratio 0.24, p = 0.03). It used 28% more turns than A, but well under B's effort.
- **Protocol fidelity:** 97% of B runs passed the gate on the first try, and all of them after the retry; all C runs passed on the first try. The harness reverted phase-1 source edits in 3 B runs (1.4%).
- **Cost of characterization tests:** B used 2.1× A's turns, 2.8× its output tokens and 3.4× its notional API cost; C used 2.3×, 3.4× and 4.0×.
- **Change size and complexity:** similar across conditions, with a median of 11–15 changed lines and about 1.4–1.6 files. Within tasks, against A at *removed*, B's patches added 1.3 more substantive lines and 0.34 more cyclomatic complexity (p = 0.02), and C's added 2.5 lines and 0.63 complexity (p < 0.001). C also added 0.7 more duplicated lines (p = 0.01). All agent patches were smaller than the reference fixes, which add a median of 14 substantive lines and 2 complexity points.

## Blind review

A fresh `claude-sonnet-5-5` call scored each of 80 successful patches at *removed* (20 per condition, drawn at random), blind to condition, from 1 to 5 on four criteria (`review/rubric.md`). The author's planned scoring of 40 of them was dropped (see the 2026-11-09 deviation), so there is no agreement measure, and this result is exploratory.

| Mean score (1–5) | A | A′ | B | C | Kruskal–Wallis p |
|---|---|---|---|---|---|
| Correctness of intent | 4.40 | 4.35 | 4.20 | 4.45 | 0.77 |
| Minimality | 4.55 | 4.05 | 4.15 | 3.85 | 0.15 |
| Readability | 4.20 | 3.90 | 3.85 | 4.10 | 0.36 |
| Consistency | 4.25 | 4.10 | 4.10 | 4.20 | 0.95 |
| Total (4–20) | 17.4 | 16.4 | 16.3 | 16.6 | 0.66 |

No condition differed from the others on any criterion. The scores sit near the top of the scale: 76% of the 320 scores are 4 or 5, none is 1, and only 10 are 2. That leaves little room to separate conditions, and with 20 patches each only large differences would show. C's low minimality is in line with the code metrics, where C added the most lines, but it is not significant here.

## Caveats

- **Power:** the pre-registered power estimate assumed regressions on about 20% of tasks that vary between runs. Here 21% of tasks regressed at all, but only 13% varied, so modest effects of B cannot be ruled out. The confidence interval for B − A includes reductions of up to 88% in the odds of a regression, as well as a 57% increase.
- **Contamination:** SWE-bench Verified predates the model's training cutoff, so the model may have seen the reference fixes.
- **One model, one agent:** all runs used Claude Code with `claude-sonnet-5-5`.
- **The A′ limit** was looser than intended, because Claude Code counts model replies while the pilot measured `num_turns`. A′ still used less effort than B in both units. See the 2026-11-09 deviation.
- **Counts of regressed tests:** missing for 7 Django runs whose test runner crashed. Their yes/no regression outcome is kept.
- **Blind review:** the only reviewer is the model that wrote the patches, so it may favour them, and nobody checked its scores against a human reviewer.
