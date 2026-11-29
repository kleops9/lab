---
title: "Characterization Tests Before Code Changes in AI Coding Agents: Effects on Regressions and Task Success"
author: Klearchos Douvantzis
date: 2026-11-09
---

# Characterization Tests Before Code Changes in AI Coding Agents: Effects on Regressions and Task Success

Klearchos Douvantzis

## Abstract

Characterization tests, which record the existing behaviour of code before it is modified, are a standard recommendation for changing code with weak test coverage. This study examines whether instructing an AI coding agent to write such tests before making a change reduces the regressions it introduces, and at what cost in task success and effort. Claude Code with `claude-sonnet-5-5` was run on 71 issues from SWE-bench Verified under four prompting conditions: direct fixing, a compute-matched exploration control, characterization tests first, and a written specification followed by characterization tests. The tests covering the affected code were removed for all 71 tasks, and retained for a random subset of 36. In total 1,068 runs were graded against broad regression suites of 58 to 13,600 stable tests per task. With tests removed, the characterization-test condition did not reduce regressions relative to direct fixing (13.1% vs. 15.0% of runs; OR = 0.43, 95% CI [0.12, 1.57], Holm-adjusted p = .41) or relative to the exploration control (11.7%). It was non-inferior in task success (+3.4 percentage points, one-sided 95% lower bound −0.7). It roughly doubled agent turns and almost tripled output tokens. Regressions were concentrated in a small number of tasks, and in every regressed run the agent's own characterization tests passed on its final code.

## 1. Introduction

When an AI coding agent resolves an issue, the success criterion is defined by the issue itself. The remaining behaviour of the code, which the change is expected to preserve, is not specified, and in a mature project it is extensive. Where the project's test suite covers the affected code, unintended changes in behaviour are usually detected when the tests are run. Where coverage is weak, they may remain undetected until they surface as new defects.

For human developers working on such code, Feathers (2004) recommends writing *characterization tests* before making changes. A characterization test records what the code currently does rather than what it is supposed to do, and therefore passes on the unmodified code by construction. After the change, a failing characterization test indicates either an intended change in behaviour, in which case the test is updated, or a regression, in which case the change is corrected.

The technique is straightforward to request from an AI agent, since it requires only an additional instruction in the prompt. It does, however, increase the work the agent performs before attempting the fix, and it is not established that tests written by the agent itself provide the protection that the technique offers human developers. This study measures the effect of the instruction on regressions and on task success in a controlled setting.

## 2. Hypotheses

Three hypotheses were tested.

- **H1.** An agent instructed to write characterization tests before changing code (condition B) introduces fewer regressions than an agent instructed only to resolve the issue (condition A), and fewer than a compute-matched control (condition A′), when the existing tests for the affected code have been removed.
- **H2.** The reduction in regressions for B relative to A is larger when the existing tests are removed than when they are present (a condition × coverage interaction).
- **H3.** B does not reduce task success relative to A by more than 5 percentage points (non-inferiority).

Condition A′ addresses a confound in the comparison between A and B. Writing characterization tests requires the agent to read the surrounding code at length, and a reduction in regressions under B could result from this additional reading rather than from the tests. A′ instructs the agent to explore the relevant code and its uses thoroughly and to verify its change, under a turn limit equal to B's mean number of turns in a pilot study. An advantage of B over A that does not extend to A′ would therefore not be attributable to the tests.

A fourth condition, C, was included for exploratory comparison. It extends B with a written specification (`SPEC.md`) that states the required behaviour, the behaviour that must remain unchanged and the acceptance criteria, and the characterization tests are directed at the behaviour that must remain unchanged.

## 3. Method

### 3.1 Tasks

Tasks were drawn from SWE-bench Verified (OpenAI, 2024), a human-validated subset of SWE-bench (Jimenez et al., 2024). Each task consists of a GitHub issue from an open-source Python project, the repository at the corresponding commit, and hidden tests that verify the fix. A pilot on five tasks of low difficulty produced no regressions in any condition, so the main study used every eligible task of greater size. Eligible tasks were those with an estimated difficulty above one hour, or those of 15 minutes to one hour whose reference patch changes at least 30 source lines or at least two source files. This yielded 71 tasks from nine repositories: Django (27), SymPy (15), Sphinx (9), Astropy (6), pytest (5), xarray (3), pylint (3), scikit-learn (2) and seaborn (1).

### 3.2 Agent and environment

All runs used Claude Code version 2.1.301 with the `claude-sonnet-5-5` model in non-interactive (headless) mode. The agent worked on a copy of the repository whose git history had been replaced by a single commit, so that the reference fix could not be retrieved from the history. Commands were executed in the task's SWE-bench container without network access. The tests used for grading were not available to the agent.

### 3.3 Conditions

All conditions shared a common prompt containing the issue text, a description of the repository and instructions for executing commands. The conditions differed only in a paragraph describing the method.

- **A (direct fix):** the agent is instructed to make the change needed to resolve the issue.
- **A′ (exploration control):** the agent is instructed to explore the relevant code thoroughly, including how it is used elsewhere, to make the change, and to verify it carefully. The run is limited to 23 turns.
- **B (characterization tests first):** the run has two phases. In phase 1 the agent may not modify source code. It is instructed to write characterization tests that pin down the current behaviour of the code it expects to change, covering normal paths, edge cases and usage by callers, and to ensure that they pass on the unmodified code. In phase 2 the agent makes the change and reruns its tests. For each failing test it must decide whether the failure reflects an intended change, in which case the test is updated with an explanatory comment, or a regression, in which case the change is corrected.
- **C (specification and characterization tests):** as B, with the specification written in phase 1.

Between the two phases of B and C, the harness reverted any modifications to source files made in phase 1 and executed the agent's characterization tests against the original code. If no tests existed or any test failed, the agent received the output and one further attempt. This guaranteed that every B and C run entered phase 2 with characterization tests that passed on the original code. Compliance was high: 97% of B runs passed this check at the first attempt and all passed after the retry, and all C runs passed at the first attempt.

### 3.4 Test coverage

Two coverage levels were defined. At the *removed* level, test modules modified by the task's reference test patch were deleted from the agent's working copy, while supporting files needed by the remaining tests were retained. At the *present* level, the repository's tests were left unchanged. All 71 tasks were run at the removed level under all four conditions. A random subset of 36 tasks was additionally run at the present level under conditions A and B. Each cell was run three times, giving 852 runs at the removed level and 216 at the present level, 1,068 in total. Runs that crashed or were interrupted by a usage limit were repeated from the beginning and were not counted as failures.

### 3.5 Outcome measures

Only the agent's changes to non-test source files were graded. Specification files, characterization tests and edits to existing test files were excluded from the graded patch.

**Task success** followed the SWE-bench criterion: all of the task's hidden FAIL_TO_PASS tests pass.

**Regression** was measured with a broader test suite fixed per repository, since the PASS_TO_PASS tests supplied by SWE-bench cover only the test files in the reference test patch and detected no regressions in the pilot. For Django the suite was the complete Django test suite of approximately 13,000 tests. For the other repositories it was either the complete test suite or the test directories of the subpackages modified by the reference patch. A test was considered *stable* if it passed in two runs on the original code and in one run with the reference patch applied. This criterion excludes flaky tests and tests whose behaviour the reference fix changes intentionally. Depending on the task, between 58 and 13,600 tests were stable. A run was classified as having a regression if at least one stable test met all of the following conditions:

1. it failed with the agent's patch applied;
2. it failed again when the suite was rerun with the patch (for Django, in reverse order, to avoid repeating test-order effects);
3. it passed when the suite was run on the original code at grading time, which excludes failures caused by the date or the environment.

**Effort** was recorded as the number of turns and output tokens reported by Claude Code.

### 3.6 Statistical analysis

Regression and task success were each modelled with a mixed-effects logistic regression, `outcome ~ condition × coverage + (1 | task)`, fitted by maximum likelihood with adaptive Gauss–Hermite quadrature. H1 was tested with the contrasts B − A and B − A′ at the removed level, with Holm's (1979) correction across the two contrasts at α = .05. Because the estimated variance between tasks was large, the H1 contrasts were also tested with likelihood-ratio tests and with a conditional (within-task) logistic regression. A Wilcoxon signed-rank test on per-task regression rates served as a further robustness check. H2 was tested with the B × coverage interaction on the 36 tasks run at both levels. For H3, B was considered non-inferior if the lower bound of a one-sided 95% confidence interval for the population-averaged difference in success, B − A, exceeded −5 percentage points.

Comparisons involving condition C, comparisons of A′ with A, effort, change size and the blind review were exploratory and are reported without correction for multiple comparisons.

## 4. Results

### 4.1 Confirmatory tests

Table 1 summarizes outcomes at the removed level, and Figure 1 shows regression and success rates at both coverage levels.

*Table 1. Outcomes by condition at the removed coverage level (71 tasks, 3 runs per condition).*

| | A | A′ | B | C |
|---|---|---|---|---|
| Runs | 213 | 213 | 213 | 213 |
| Task success | 54.0% | 65.3% | 57.7% | 59.2% |
| Runs with a regression | 15.0% | 11.7% | 13.1% | 10.8% |
| Mean turns | 10.8 | 13.8 | 22.1 | 24.6 |
| Mean output tokens | 2,640 | 3,630 | 7,490 | 8,970 |

![Regression and task success rates by condition and coverage level, with 95% intervals obtained by resampling tasks](fig_rates.png)

*Figure 1. Regression rate (left) and task success rate (right) per run, by condition and coverage level. Error bars are 95% intervals obtained by resampling tasks.*

**H1 was not supported.** At the removed level, 13.1% of B runs and 15.0% of A runs had a regression (OR = 0.43, 95% CI [0.12, 1.57], Holm-adjusted p = .41). The regression rate under A′ was 11.7%, lower than under B (OR for B − A′ = 1.98, Holm-adjusted p = .41). The likelihood-ratio tests and the conditional logistic regression led to the same conclusions. In the per-task Wilcoxon test (p = .19), only five tasks differed between B and A, four with fewer regressions under B and one with more.

**H2 could not be evaluated.** At the present level, regressions occurred on 3 of the 36 tasks. On each of these tasks every run regressed under both A and B, so the data contain no within-task variation from which the interaction could be estimated (OR 95% CI [0.002, 8,700]).

**H3 was supported.** Task success under B exceeded that under A by 3.4 percentage points, with a one-sided 95% lower bound of −0.7 points, above the non-inferiority margin of −5 points. At the present level the difference was +6.9 points, with a lower bound of +1.0.

### 4.2 Distribution of regressions across tasks

Regressions were concentrated in a small number of tasks. Of the 71 tasks, 15 produced a regression in at least one run. On 6 of these, every run in every condition regressed, and the same tests failed in each run. On pytest-5787, for example, all patches stopped raising a `RuntimeError` expected by an existing test, and on astropy-13398 all patches exceeded a tolerance of 1e-7 in a coordinate transformation test. Only 9 tasks varied in outcome between runs, and these tasks carry all of the information about differences between conditions. The confidence interval for B − A is correspondingly wide. It is compatible with a reduction of up to 88% in the odds of a regression and with an increase of up to 57%.

### 4.3 Behaviour of the characterization tests

In all 51 runs under B or C that produced a regression, the agent's characterization tests passed on its final code. In these runs, either the characterization tests did not cover the behaviour that was broken, or the agent classified the change as intended and updated the corresponding test, as the phase 2 instructions permitted.

### 4.4 Exploratory results

Condition C had the lowest regression rate (10.8%). In the conditional logistic regression, its odds of a regression were lower than those of A (OR = 0.15, p = .007). The comparison with B was weaker (OR = 0.30, p = .09).

Condition A′ had the highest task success rate (65.3% vs. 54.0% for A; conditional OR = 5.4, p < .001; against B, OR = 3.2, p = .003). It also had lower odds of a regression than A (OR = 0.24, p = .03), while using 28% more turns than A.

Relative to A, B used 2.1 times as many turns, 2.8 times as many output tokens and 3.4 times the estimated API cost. The corresponding ratios for C were 2.3, 3.4 and 4.0.

Within tasks, patches under B added on average 1.3 more substantive lines and 0.34 more units of cyclomatic complexity than patches under A (p = .02), and patches under C added 2.5 lines and 0.63 units (p < .001). A blind review of 80 successful patches, 20 per condition, rated each patch from 1 to 5 on correctness of intent, minimality, readability and consistency with the surrounding code. No criterion differed significantly between conditions (Kruskal–Wallis, all p ≥ .15). The review was performed by `claude-sonnet-5-5`, the model that wrote the patches, with a separate call for each patch, and 76% of its ratings were 4 or 5. The plan also called for the author to score 40 of the patches, so that agreement could be measured. This was dropped after the model had scored all patches and before the conditions were revealed, so its ratings were not checked by a person.

## 5. Discussion

The instruction to write characterization tests before changing code was followed in nearly every run and approximately doubled the agent's effort, but it produced no detectable reduction in regressions. It also produced no loss of task success. The absence of a detectable effect should not be read as evidence of no effect. Because most regressions occurred on tasks where every condition failed in the same way, the comparison rests on nine tasks, and the confidence interval admits both a substantial benefit and a moderate harm.

The behaviour of the characterization tests offers a partial explanation for the null result on H1. The tests were written by the same agent that subsequently made the change, and they reflected that agent's judgement about which behaviour was relevant. In every regressed run, the tests either did not cover the broken behaviour or were revised to accept it. The technique therefore did not provide an independent check on the agent's understanding of the code.

The exploratory results suggest two directions for further work, although they require confirmation. The exploration control A′ achieved the highest success rate and fewer regressions than direct fixing, at a cost well below that of B. Condition C, in which the agent stated explicitly which behaviour must remain unchanged before writing its tests, had the lowest regression rate. On the six tasks that regressed in every run, no condition had any effect.

## 6. Limitations

- SWE-bench Verified predates the model's training cutoff, and the model may have been exposed to the reference fixes.
- All runs used a single agent and a single model. Agents and models that write tests differently may produce different results.
- Weak coverage was simulated by deleting test modules. This differs from code that has never been tested, since the remaining tests and project conventions were still available to the agent.
- The turn limit for A′ was looser than intended, because Claude Code limits model replies, while the pilot measured tool round trips. A′ nonetheless used less effort than B by both measures, and the looser limit can only have favoured A′ in the comparison with B.
- The blind review rests on the model that wrote the patches, which may favour them. The planned second review by the author was not carried out.
- The number of tasks that varied in outcome between runs (nine) limits statistical power. Effects of moderate size in either direction cannot be excluded.

## 7. Conclusion

In this experiment, instructing an AI coding agent to write characterization tests before changing code did not detectably reduce regressions on real-world issues with weak test coverage. It did not reduce task success, but it substantially increased effort. The agent's characterization tests passed in every run in which a regression occurred. Characterization tests remain a reasonable practice for human developers. For AI agents, these results do not support adding the instruction as a safeguard against regressions, and they indicate that existing test suites and code review remain necessary for detecting them.

## Data and code

The analysis code, prompts, pre-registration, review packets and per-run results are at [github.com/kleops9/lab](https://github.com/kleops9/lab/tree/main/characterisation-tests). The transcripts of the runs are not included, because of their size.

## Corrections

**29 November 2026.** Section 4.4 now says that the blind review was made by the same model as the agent, in separate calls, and that the planned scoring by the author was dropped. Both were recorded in the study's pre-registration as deviations but were missing or imprecise here. No result is changed.

## References

Feathers, M. C. (2004). *Working Effectively with Legacy Code*. Prentice Hall.

Holm, S. (1979). A simple sequentially rejective multiple test procedure. *Scandinavian Journal of Statistics*, 6(2), 65–70.

Jimenez, C. E., Yang, J., Wettig, A., Yao, S., Pei, K., Press, O., & Narasimhan, K. (2024). SWE-bench: Can language models resolve real-world GitHub issues? In *Proceedings of the Twelfth International Conference on Learning Representations (ICLR 2024)*.

OpenAI. (2024). *Introducing SWE-bench Verified*. https://openai.com/index/introducing-swe-bench-verified/
