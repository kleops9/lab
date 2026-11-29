---
title: "Specifications and Characterization Tests Written in Advance: Effects on Code Reading and Token Use in an AI Coding Agent"
author: Klearchos Douvantzis
date: 2026-11-14
---

# Specifications and Characterization Tests Written in Advance: Effects on Code Reading and Token Use in an AI Coding Agent

Klearchos Douvantzis

## Abstract

Documentation and tests are often recommended as a way to help AI coding agents work in unfamiliar code. The argument is that an agent that can read a description of the code, or run tests that pin down its behaviour, needs to read less of the code itself. This study tests whether such artifacts, written in advance, reduce the amount of source code an agent reads and the number of tokens it consumes, without reducing task success.

Claude Code with `claude-sonnet-5-5` was run on 71 issues from SWE-bench Verified under four conditions:
- no artifact;
- a written specification of the code involved;
- characterization tests of that code;
- both.

The artifacts were written once per task by the same agent, in separate sessions that never saw the issue. 852 runs were analysed according to a pre-registered plan.

The specification did not change total token use (ratio to no artifact 1.01, 95% CI [0.94, 1.08]). The characterization tests increased it by 16% ([1.09, 1.24], Holm-adjusted p < .001), and the two together by 6% (Holm-adjusted p = .13). No condition significantly reduced the amount of source code read. Task success did not differ detectably from no artifact. It was non-inferior for the specification and for both artifacts together. For the tests alone it was non-inferior in the pre-registered model, but not in a post hoc comparison by task.

The agent consulted the specification in about half of the runs, mostly by searching it for a keyword, and then read the same source code. Writing an artifact cost 1.6 to 2.4 times the tokens of a run without one, and no saving was detected from which it could be recovered. A follow-up without the directory hint in the prompt found that the agent did not read more code when it had to find the code itself (token ratio 0.95), leaving little for an artifact to save on these tasks.

## 1. Introduction

Before an AI coding agent can change code, it has to find and understand the relevant parts. It does so by searching and reading files, and the output of every search and read stays in the model's context for the rest of the run. Each later model call therefore re-sends it. Reading is consequently one of the main drivers of the tokens an agent consumes, and tokens determine both cost and the time a task takes.

A common recommendation is to give agents documentation of the codebase, or tests that describe its behaviour, so that they can orient themselves without reading the code at length. Two kinds of artifact are natural candidates:
- a **specification** that describes what each module does, how the modules fit together and which behaviour their callers rely on;
- **characterization tests** (Feathers, 2004), which record what the code currently does and can be run to check a change.

Either could, in principle, replace part of the agent's exploration. Either could also add to it: the artifact has to be read, and once read it is carried in the context like any other tool output.

A previous experiment in this series (Douvantzis, 2026) asked the agent to write characterization tests itself, before changing the code. Writing them in the same session cost 2.6 to 3 times the tokens of a direct fix and did not detectably reduce regressions. This study asks a different question. It takes artifacts that already exist, written once per task in advance, and measures whether the agent that resolves the issue reads less code and uses fewer tokens when they are available. If so, an artifact could pay for its writing cost over the tasks that use it.

## 2. Hypotheses

Each artifact condition (S: specification; T: characterization tests; ST: both) was compared with the condition without an artifact (N).

- **H1 (reading).** The agent reads less source code.
- **H2 (tokens).** Total token use differs from N. The test was two-sided, because the artifact itself has to be read and carried, and may increase the total as well as reduce it.
- **H3 (success).** Task success is no more than 5 percentage points below N (non-inferiority).

The comparison of ST with S and with T, effort, cost, the use of the artifacts, the number of tasks an artifact must serve to repay its writing cost, and regressions were exploratory.

## 3. Method

### 3.1 Tasks

The tasks were the 71 SWE-bench Verified (OpenAI, 2024; Jimenez et al., 2024) issues used in the previous experiment. They were selected as tasks with an estimated difficulty above one hour, or of 15 minutes to one hour with a reference patch of at least 30 source lines or two source files. They come from nine Python repositories: Django (27), SymPy (15), Sphinx (9), Astropy (6), pytest (5), xarray (3), pylint (3), scikit-learn (2) and seaborn (1).

In every run, the test modules modified by the task's reference test patch were deleted from the agent's working copy. Weak test coverage of the affected code was simulated in this way, and the characterization tests in T and ST became the only tests of that behaviour in the repository.

For each task, the directories of the source files changed by the reference patch were named in the prompt of every condition. The artifacts covered the same directories. Naming the directories in every condition ensured that the artifacts gave no additional hint about where the change belonged.

### 3.2 Agent and environment

All runs used Claude Code version 2.1.301 with the `claude-sonnet-5-5` model in non-interactive mode, with a limit of 60 turns. The agent worked on a copy of the repository whose git history had been replaced by a single commit. Commands were executed in the task's SWE-bench container without network access, and the tests used for grading were not available to the agent.

### 3.3 Artifacts

Two artifacts were written for each task, each in a fresh Claude Code session with the same model and the same restricted environment. Neither session saw the issue.

- The **specification** session wrote a file `SPEC.md` describing the modules in the task's directories: what each part does, how the parts fit together, who calls them, the behaviour callers rely on, and how to run their tests. A maximum of 1,500 words was requested, and any other edits were undone.
- The **characterization tests** session wrote test files that pin down the current behaviour of the same code, with a requested maximum of 400 lines. The harness ran the tests on the unmodified code. If any failed, the session received the output and one further attempt, and test modules that still failed would have been removed.

One artifact of each kind was written per task and shared by all of that task's runs. The tokens used to write it were recorded.

### 3.4 Conditions

All conditions shared a common prompt containing the issue text, a description of the environment, the directories involved and the instruction "make the change needed to resolve the issue". They differed only in what was present in the repository and in one or two sentences of the prompt.

- **N:** no artifact.
- **S:** `SPEC.md` at the repository root. The prompt stated that it describes the code and instructed the agent to read it before exploring the code and to use it to find its way around.
- **T:** the characterization tests, in place. The prompt named them, stated that they pin down the current behaviour of the code, and instructed the agent to read them before exploring the code; it added that they can be run to check the change.
- **ST:** both artifacts and both sentences.

The artifacts were part of the base commit, so they never appeared in the agent's patch. Each of the 284 cells (71 tasks × 4 conditions) was run three times, giving 852 runs. Runs interrupted by a usage limit were repeated from the beginning. Three runs were repeated in this way, one each in S, T and ST, and no run crashed.

### 3.5 Outcome measures

**Total tokens** were the sum of input, cache-write, cache-read and output tokens over the run, as reported by Claude Code. This is the volume of text the model processes. Because cache reads are billed at a tenth of the input price, the estimated API cost was reported as a secondary outcome.

**Source code read** was the number of characters of tool output from reading files that were neither tests nor artifacts, from file searches, and from shell commands that read or listed files. The number of distinct source files read was also recorded. A *carried* measure weighted each tool output by the number of model calls that followed it, since that is how often it was re-sent.

**Task success** followed the SWE-bench criterion: all of the task's hidden FAIL_TO_PASS tests pass. Only changes to non-test source files were graded.

**Regression** was measured as in the previous experiment, against a broader test suite with tests that were stable on the original code.

**Artifact use** was derived from the agent's tool calls:
- whether it opened the specification, and how;
- whether it read and ran the characterization tests;
- whether the tests still passed on its final code.

### 3.6 Statistical analysis

H2 was tested with a linear mixed model, `log(total tokens) ~ condition + (1 | task)`, with N as the reference. The contrasts S − N, T − N and ST − N are reported as ratios of geometric means, with Holm's (1979) correction across the three at α = .05. H1 used the same model for log(1 + source characters read). H3 used a mixed-effects logistic regression with adaptive Gauss–Hermite quadrature. A condition was non-inferior if the one-sided 95% lower bound of its population-averaged difference in success from N exceeded −5 percentage points. A Wilcoxon signed-rank test on per-task mean log tokens served as a robustness check.

Three sensitivity analyses were added after publication and are post hoc. The differences in success were also compared by task, with one-sided 95% lower bounds from a paired *t* interval and from resampling tasks, because the pre-registered model leaves out effects that vary between tasks. The mean token saving was given a 95% interval by resampling tasks. The H1 model was refitted after correcting two classification errors in the reading measure (Section 6).

For the break-even analysis, the number of tasks an artifact must serve to repay its writing cost was computed per task as k = (tokens to write the artifact) / (mean tokens under N − mean tokens under the condition). k is undefined where the condition saves nothing.

Apart from these sensitivity analyses, the plan, including the prompts and settings, was fixed and recorded before any data from the main run were collected.

### 3.7 Pilot

A pilot on 10 further Django tasks preceded the main study. In its first round, the prompts named the artifacts and asked the agent to use them, without asking it to read them first. The agent opened the specification in 3 of 40 runs and read the characterization tests in 4 of 40. It went directly from the issue and the named directories to the source code, and no condition differed from N in token use.

Since an artifact that is not consulted cannot answer the question, the prompts were revised to instruct the agent to read the artifact before exploring the code. This was the one revision the plan allowed. In the second round the agent opened the specification in 25 of 40 runs and read the tests in 18 of 20 T runs. The plan was then fixed.

## 4. Results

### 4.1 Confirmatory tests

Table 1 summarizes outcomes by condition, and Figure 1 shows the estimated effects.

*Table 1. Outcomes by condition (71 tasks, 3 runs per condition).*

| | N | S | T | ST |
|---|---|---|---|---|
| Runs | 213 | 213 | 213 | 213 |
| Mean total tokens | 105,000 | 105,000 | 122,000 | 112,000 |
| Median total tokens | 84,000 | 84,000 | 96,000 | 94,000 |
| Mean source characters read | 6,970 | 7,490 | 6,800 | 7,180 |
| Mean distinct source files read | 1.10 | 1.25 | 1.24 | 1.25 |
| Mean model calls | 7.9 | 7.6 | 8.3 | 8.0 |
| Task success | 53.1% | 54.9% | 52.1% | 54.0% |
| Runs with a regression | 13.6% | 13.1% | 14.6% | 14.1% |
| Mean estimated cost (USD) | 0.076 | 0.079 | 0.088 | 0.080 |

![Ratios of total tokens and of source code read to the no-artifact condition, and task success rates, by condition](fig_ratios.png)

*Figure 1. Left and centre: total tokens and source code read, as ratios of geometric means to condition N, with 95% confidence intervals from the mixed model. Right: task success rate per run, with 95% intervals obtained by resampling tasks.*

**H2: no artifact reduced token use, and the tests increased it.**
- **S:** total tokens were unchanged (ratio 1.01, 95% CI [0.94, 1.08], Holm-adjusted p = .81). The interval excludes a reduction of more than 6%.
- **T:** tokens increased by 16% (1.16, [1.09, 1.24], Holm-adjusted p < .001).
- **ST:** tokens increased by 6% (1.06, [1.00, 1.14]), which was not significant after correction (Holm-adjusted p = .13).

The per-task Wilcoxon test agreed for S (p = .41) and T (p < .001), and placed ST just below the conventional threshold (p = .048, with fewer tokens than N on 30 of 71 tasks). The residual standard deviation of log tokens was 0.35, close to the value assumed in the power analysis. The study could therefore detect changes of about 15%.

**H1: no artifact significantly reduced the amount of source code read.**
- **S:** 7% more source characters than N (1.07, [0.98, 1.16], Holm-adjusted p = .30).
- **ST:** 5% more (1.05, [0.96, 1.15], Holm-adjusted p = .30).
- **T:** 9% fewer (0.91, [0.84, 0.99], unadjusted p = .04), but not significant after correction (Holm-adjusted p = .11).

In exploratory comparisons, S and ST read 11% and 10% more distinct source files than N, not fewer.

**H3: task success was non-inferior in all three conditions in the pre-registered model, but for T this depends on the model.** The population-averaged differences from N were:
- S: +1.7 percentage points (one-sided 95% lower bound −1.9);
- T: −0.8 points (lower bound −4.3);
- ST: +0.8 points (lower bound −2.7).

Compared by task (post hoc), the lower bounds were −3.2 points for S, −5.7 for T and −3.5 for ST from the paired *t* interval, and −2.8, −5.6 and −3.3 from resampling tasks. S and ST remain above the margin of −5 points, and T does not. T resolved more runs than N on 6 tasks and fewer on 10. A loss of success of slightly more than 5 points under T can therefore not be excluded.

### 4.2 Break-even

Writing a specification cost on average 249,000 tokens (median 188,000), and writing the characterization tests 165,000 (median 140,000). This is 2.4 and 1.6 times the mean tokens of a run under N.

Under S, the mean saving per run was 300 tokens, with a 95% interval from −7,200 to 8,400 obtained by resampling tasks (post hoc). No saving was detected, so no number of tasks can be given after which a specification would repay its writing cost. Under T and ST, runs used more tokens than N on average, so there was no average saving from which to recover the cost.

Per task, S used fewer tokens than N on 30 of 71 tasks, with a median k of 15 on those tasks. T saved tokens on 26 tasks (median k = 21) and ST on 28 (median k = 28). On the remaining 58% to 63% of tasks, the artifact saved nothing, and where it did save tokens, the difference from N was within the run-to-run variation. These figures assume that an artifact remains accurate across all the tasks it serves.

### 4.3 Use of the artifacts

*Table 2. Use of the artifacts (213 runs per condition).*

| | S | T | ST |
|---|---|---|---|
| Opened the specification | 117 (55%) | – | 116 (54%) |
| … read the whole file | 11 | – | 10 |
| … only searched it for a keyword | 88 | – | 98 |
| Read the characterization tests | – | 200 (94%) | 13 (6%) |
| Ran the characterization tests | – | 116 | 86 |
| Characterization tests passed on the final code | – | 209 | 201 |

Despite the instruction to read the specification first, the agent opened it in only about half of the runs. When it did, it mostly searched it for a keyword, as it would search source code. The specifications averaged 11,600 characters, and the runs that opened one took in a median of 833 (S) and 572 (ST) characters of it. Runs that opened the specification used no fewer tokens than runs that did not, relative to the same task under N (ratios 1.04 and 0.97 in S).

The characterization tests were read in nearly every T run, and they were run in about half. When both artifacts were present, the agent read the tests in only 6% of runs and ran them in 40%. Its behaviour resembled S with an additional test run.

### 4.4 Exploratory results

**Where the extra tokens came from.** The carried tokens from reading source code were nearly identical across conditions, between 15,300 and 16,100 per run. The artifacts were added on top of this reading:
- S and ST carried about 2,200 to 2,400 tokens of specification;
- T carried 6,700 tokens of test code and about twice the test-run output of N (2,500 tokens against 1,300).

**Effort and cost.** Relative to N, T used 6% more model calls, 17% more turns and 18% more wall time. Every artifact condition increased estimated cost: S by 6%, T by 17% and ST by 8%. This includes S, whose total tokens were unchanged, because it wrote 7% more to the prompt cache and produced 4% more output, both of which are priced well above the cache reads.

**ST against S and T.** ST used about the same tokens as S (ratio 1.06, [0.99, 1.13]). It used fewer tokens than T (0.91, [0.86, 0.98]) but read more source code (1.15, [1.06, 1.26]).

**Regressions.** Regressions did not differ between conditions (odds ratios against N between 0.80 and 1.55, all p ≥ .51). As in the previous experiment, six tasks regressed in every run of every condition.

**Repositories and artifact size.** T used more tokens than N in every repository. The effect of S varied between repositories from 0.92 (SymPy, 15 tasks) to 1.55 (seaborn, 1 task), and was 0.99 on Django's 27 tasks. Longer specifications were weakly associated with lower token ratios for S (Spearman ρ = −0.25, p = .03, uncorrected).

### 4.5 Follow-up: without the directory hint

Every prompt in the main study named the directories involved, which might have hidden a saving: an agent that has to locate the code itself could benefit more from a specification. To test whether such a saving was possible, condition N was run again on all 71 tasks, three times each, with the line naming the directories removed from the prompt (condition N0, 213 runs). These runs were graded with the SWE-bench tests only. The decision rule was written down before the runs. It was committed to the study's repository together with the results, so this order cannot be verified from the repository's history:
- a token ratio of N0 to N of at least 1.25 would indicate room for a specification to save tokens;
- a ratio of 1.10 or less would indicate little room.

Without the hint, the agent did not read more code or use more tokens (Table 3). It used 5% fewer tokens than N (ratio 0.95, 95% CI [0.89, 1.02]) and read 7% fewer source characters (0.93, [0.87, 1.00]), and task success was 54.5% against 53.1%. N0 used more tokens than N on 30 of 71 tasks.

In 198 of the 213 runs, the agent's first action was a text search, which in 129 of them was for a name that appears in the issue. The median run made three tool calls before its first edit. The issues already identify the code concerned, so the directory line added nothing.

*Table 3. N without the directory line (N0) against N (71 tasks, 3 runs each).*

| | N | N0 | Ratio N0/N (95% CI) |
|---|---|---|---|
| Mean total tokens | 105,000 | 100,000 | 0.95 [0.89, 1.02] |
| Mean source characters read | 6,970 | 6,330 | 0.93 [0.87, 1.00] |
| Mean distinct source files read | 1.10 | 1.05 | 0.99 [0.94, 1.04] |
| Mean model calls | 7.9 | 7.7 | 0.97 [0.92, 1.03] |
| Task success | 53.1% | 54.5% | – |

## 5. Discussion

The artifacts did not reduce the agent's reading or its token use. The specification was neutral in tokens and slightly increased cost. The characterization tests made runs more expensive, and neither had a detectable effect on task success.

The previous experiment's data indicate why the potential saving was small. On these tasks the agent reads little code: about one source file per run, in targeted slices located by searching. The issue text often names the function concerned, and the prompt named the directories. In the previous experiment's direct-fix runs, the tokens attributable to reading source code, carried through the run, made up about 11% of a run's total. Even an artifact that replaced all of that reading at no cost of its own could have saved at most that much.

The artifacts did not replace any of it. The agent treated the specification as one more file to search, found the relevant section, and then read the source code it pointed to. A description of the code was not accepted as a substitute for the code itself, which the agent needed in order to make the change. The characterization tests offered something the agent used: it read them and ran them as a check. That additional verification was paid for in tokens and produced no measurable gain in success.

The named directories might have given every condition the main benefit a specification could offer. The follow-up shows that they did not: without them, the agent found the code just as quickly, by searching for names taken from the issue. On these tasks, then, there was little search for any artifact to shorten. A specification might still save tokens on tasks where locating or understanding the code takes real exploration, such as issues that describe a symptom without naming the code, or changes that span many modules. This study does not test such tasks.

## 6. Limitations

- **Same model writes and reads.** The artifacts were written by the same model that read them, one per task. Specifications written by people, or written to a different standard, might be used differently.
- **Directories named in every prompt.** The follow-up without the hint (Section 4.5) found no additional search to save. It ran only condition N, a few days after the main study and not randomised against it.
- **Small tasks.** The tasks are SWE-bench issues with localized fixes. Tasks that require changes across a larger part of a codebase were not studied.
- **Contamination.** SWE-bench Verified predates the model's training cutoff. Familiarity with the repositories may reduce the need to read code in every condition.
- **Staleness.** The break-even analysis assumes that an artifact remains accurate across all the tasks it serves. In practice, artifacts go out of date as code changes, which makes the estimates optimistic.
- **Single agent and model.** All runs used one agent and one model.
- **Non-inferiority of T.** The conclusion that the tests did not lower success by more than 5 points holds in the pre-registered model but not in the comparison by task (Section 4.1).
- **Reading measure.** Tool calls were classified by patterns in the command. Some output of Python programs was counted as source code, and some reading of source files with `pytest` in their path was counted as running tests. One or both affected 26% of runs. With both corrected, the ratios to N were 1.08 (S), 0.92 (T) and 1.05 (ST), all Holm-adjusted p ≥ .13, and no conclusion changed.

## 7. Conclusion

In this experiment, a specification or characterization tests written in advance did not make an AI coding agent read less code or use fewer tokens on real-world issues. The specification left token use unchanged. The tests increased it by 16%, and the two together by 6%, the latter not significantly. No condition changed task success detectably, although for the tests alone a loss of slightly more than 5 points cannot be excluded.

The agent consulted the specification in about half of the runs, mostly by searching it, and then read the same source code it would have read without it. Since writing an artifact cost more than a run and no saving was detected, there is no evidence that the artifacts paid for themselves on these tasks. A follow-up without the directory hint showed that the agent finds the code from the issue alone, so there was little for an artifact to save. For agents working on localized changes, where the relevant code is easy to find, these results do not support writing specifications or characterization tests in order to reduce token use.

## Data and code

The analysis code, prompts, pre-registration, artifacts and per-run results are at [github.com/kleops9/lab](https://github.com/kleops9/lab/tree/main/token-efficiency). The transcripts of the task runs are not included, because of their size.

## Corrections

**29 November 2026.** Non-inferiority of task success under T is now reported as dependent on the model, after a post hoc comparison by task. The estimate that a specification repays its cost after about 760 tasks was removed, because the saving it was based on cannot be told apart from zero. The limits of the reading measure and of the follow-up's decision rule are now stated. The results of the pre-registered analysis are unchanged.

## References

Douvantzis, K. (2026). *Characterization tests before code changes in AI coding agents: Effects on regressions and task success*. Unllock Lab. https://unllock.com/lab/characterization-tests/

Feathers, M. C. (2004). *Working Effectively with Legacy Code*. Prentice Hall.

Holm, S. (1979). A simple sequentially rejective multiple test procedure. *Scandinavian Journal of Statistics*, 6(2), 65–70.

Jimenez, C. E., Yang, J., Wettig, A., Yao, S., Pei, K., Press, O., & Narasimhan, K. (2024). SWE-bench: Can language models resolve real-world GitHub issues? In *Proceedings of the Twelfth International Conference on Learning Representations (ICLR 2024)*.

OpenAI. (2024). *Introducing SWE-bench Verified*. https://openai.com/index/introducing-swe-bench-verified/
