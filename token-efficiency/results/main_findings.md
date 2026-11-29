# Main findings

**Result.** Giving the agent a spec or characterization tests written beforehand did not make it read less code or use fewer tokens.
- **Spec (S):** used the same tokens as no artifact (ratio 1.01, 95% CI 0.94–1.08).
- **Tests (T):** used 16% more tokens (1.09–1.24).
- **Both (ST):** about 6% more, a difference that is not significant.
- **Source reading:** no condition reduced it significantly.
- **Task success:** non-inferior in all three conditions in the pre-registered model. For T this does not hold in a post hoc comparison by task.

No saving per task was detected, so there is nothing from which the artifacts' writing cost could be paid back.

The plan is in `prereg/preregistration.md` (frozen 2026-11-10). All numbers come from `analysis/main.py`, run on `results/runs.csv` (from `analysis/collect.py`). The pilot is excluded from these numbers; its results are in `pilot_findings.md`.

## Run
- **Dates.** 2026-11-10 to 2026-11-14.
- **Scale.** 71 tasks, 142 artifact sessions, and 852 runs: 213 per condition, 3 per task and condition.
- **No task dropped.** Every tests artifact passed its gate: 68 on the first try and 3 after the retry. No test file was dropped, and no second attempt was needed.
- **Re-runs.** Three runs stopped at a Claude usage limit and were run again from the start, one each in S, T and ST. No run crashed.
- **Grading statuses.** 838 runs graded normally. 12 had `tests_crashed`: every run of django-10554, as in characterisation-tests. 2 had empty patches, where the agent finished without changing code; they count as unresolved.
- **No run hit the 60-turn limit.**
- **Harness.** The runs went task by task (`scripts/main_chain.sh`), as stated in the freeze. Twice the chain stopped and was restarted with no change, and finished work was skipped:
  - an image pull failed on sympy-13877;
  - the machine rebooted.

## Confirmatory results
### H2: total tokens (two-sided)
Linear mixed model `log(total_tokens) ~ condition + (1 | task)`, with Holm correction across the three contrasts.

| | N | S | T | ST |
|---|---|---|---|---|
| Mean tokens | 105k | 105k | 122k | 112k |
| Median tokens | 84k | 84k | 96k | 94k |
| Ratio to N (95% CI) | – | 1.01 (0.94–1.08) | **1.16 (1.09–1.24)** | 1.06 (1.00–1.14) |
| Holm-adjusted p | – | 0.81 | < 0.001 | 0.13 |

T uses more tokens than N. S and ST do not differ from N at α = 0.05. For S, the CI rules out a saving of more than 6%.

The residual SD of log tokens was 0.35, close to the 0.31 assumed in §8 and well below the pilot's 0.46. So the study could detect changes of about 15%, as planned.

### H1: source code read
The same model, for `log(1 + source characters read)`.

| | N | S | T | ST |
|---|---|---|---|---|
| Mean source characters | 6,970 | 7,490 | 6,800 | 7,180 |
| Ratio to N (95% CI) | – | 1.07 (0.98–1.16) | 0.91 (0.84–0.99) | 1.05 (0.96–1.15) |
| Holm-adjusted p | – | 0.30 | 0.11 | 0.30 |

No condition reads significantly less source code after correction. T's 9% reduction has an unadjusted p of 0.04. The spec, if anything, goes the other way:
- S opened 11% more distinct source files than N (1.05–1.17, exploratory);
- ST opened 10% more (1.04–1.16).

### H3: task success (non-inferiority, margin −5 points)
Mixed logistic model with characterisation-tests' `glmm.py`; population-averaged difference from N, with a one-sided 95% lower bound.

| | N | S | T | ST |
|---|---|---|---|---|
| Resolved (raw) | 53.1% | 54.9% | 52.1% | 54.0% |
| Difference from N | – | +1.7 pts | −0.8 pts | +0.8 pts |
| One-sided 95% lower bound | – | −1.9 | −4.3 | −2.7 |
| Non-inferior | – | yes | yes | yes |

T's lower bound, at −4.3 points, comes closest to the margin.

**Post hoc, by task** (`analysis/sensitivity.py`, added 2026-11-29). The model treats the runs of a cell as independent given the task, so it leaves out effects that vary between tasks. The one-sided 95% lower bounds of the per-task differences are:

| | S | T | ST |
|---|---|---|---|
| Paired *t* | −3.2 | −5.7 | −3.5 |
| Resampling tasks | −2.8 | −5.6 | −3.3 |
| Tasks better / worse than N | 10 / 10 | 6 / 10 | 7 / 8 |

S and ST stay above the margin. T does not, so its non-inferiority depends on the model.

### Robustness: per-task Wilcoxon on mean log tokens
| | S | T | ST |
|---|---|---|---|
| Tasks with fewer tokens than N | 32/71 | 26/71 | 30/71 |
| Median per-task ratio | 1.03 | 1.11 | 1.05 |
| p | 0.41 | < 0.001 | 0.048 |

This agrees with the model for S and T. For ST, the per-task test is just under 0.05 while the model's Holm-adjusted p is 0.13. Both put ST's extra tokens at about 5%.

### Break-even
k = (tokens to write the artifact) / (N's mean tokens − the condition's mean tokens), per task. For ST, the cost is both artifacts.

| | S | T | ST |
|---|---|---|---|
| Mean tokens to write the artifact | 249k | 165k | 414k |
| Mean saving per task run | 0.3k | −16.8k | −6.8k |
| Tasks where it saves nothing (k undefined) | 41/71 (58%) | 45/71 (63%) | 43/71 (61%) |
| Median k, on the tasks where it saves | 15 | 21 | 28 |
| Tasks with k ≤ 10 | 8 | 9 | 5 |

No artifact was found to pay for itself (95% intervals from resampling tasks, post hoc, `analysis/sensitivity.py`):
- **S:** the average saving is 300 tokens per run (−7,200 to 8,400), which cannot be told apart from zero, against 249k to write the spec.
- **T and ST:** the average saving is negative: −16,800 (−29,700 to −5,300) and −6,800 (−15,000 to 1,400).

The tasks where an artifact does save tokens are scattered. On those tasks, the per-task differences are within the run-to-run noise (residual SD 0.35, three runs per cell). This all assumes the artifact never goes stale (§6).

## Exploratory results
### Cost, effort and time (ratio to N, unadjusted 95% CI)
| | S | T | ST |
|---|---|---|---|
| Notional cost | 1.06 (1.01–1.10) | 1.17 (1.12–1.22) | 1.08 (1.04–1.13) |
| Replies (model calls) | 0.97 (0.92–1.02) | 1.06 (1.01–1.12) | 1.01 (0.96–1.07) |
| Turns | 1.05 (0.99–1.10) | 1.17 (1.11–1.24) | 1.11 (1.05–1.17) |
| Wall time | 1.02 (0.95–1.10) | 1.18 (1.10–1.27) | 1.07 (0.99–1.15) |

Every treatment costs more than N in notional cost, even S, whose total tokens are unchanged. S writes 7% more to the cache than N (10.2k against 9.5k tokens) and produces 4% more output, and both are priced well above the cache reads it saves (1%).

### Where T's extra tokens come from
Carried tokens weight each tool output by the number of model calls that follow it.
- **Source:** carried tokens are about the same in all four conditions (15.3k–16.1k).
- **T adds two things:**
  - the tests file, at 6.7k carried tokens;
  - about twice as many carried tokens from test runs: 2.5k, against 1.3k in N.
- **S and ST** carry about 2.2k–2.4k tokens of spec.

The artifacts are added on top of the source reading instead of replacing it.

### ST against S and T
- **Against S:** ST is close, with tokens 1.06 (0.99–1.13) and source characters 0.99.
- **Against T:** ST uses fewer tokens, 0.91 (0.86–0.98), but reads more source, 1.15 (1.06–1.26).

Given both artifacts, the agent behaves like S plus a test run. It read the provided tests in only 13 of 213 ST runs.

### Artifact use
| | S | T | ST |
|---|---|---|---|
| Opened `SPEC.md` | 117/213 (55%) | – | 116/213 (54%) |
| …as its first tool call | 57 | – | 28 |
| …read the whole file | 11 | – | 10 |
| …only searched it with Grep | 88 | – | 98 |
| Spec characters taken in, median of runs that opened it | 833 | – | 572 |
| Read the provided tests | – | 200/213 (94%) | 13/213 (6%) |
| Ran the provided tests | – | 116/213 | 86/213 |
| Provided tests pass on the final code | – | 209/213 | 201/213 |
| Edited an artifact | 3 | 17 | 9 |

The specs average 11,600 characters, and the agent mostly searched them for a keyword instead of reading them. Fidelity (§7) holds for S and ST, but only just: 55% of S runs opened the spec at all.

Runs that opened the artifact did not use fewer tokens than those that didn't (per-task ratio to N):

| | Opened the artifact | Didn't |
|---|---|---|
| S | 1.04 | 0.97 |
| ST | 1.10 | 1.02 |
| T | 1.16 | 1.27 (13 runs) |

### Regressions on the broader suite
Runs with a regression: N 29, S 28, T 31, ST 30. The GLMM odds ratios against N are S 0.80, T 1.55 and ST 1.25, with p ≥ 0.51 for all three.

Six tasks regress in every run, in every condition. sympy-13091 is one: all 12 runs break the same 10 code-generation tests, as all 12 runs did in characterisation-tests. The reference fix changes 21 files, and the agent's narrower fix breaks those tests.

### Artifacts
| | Spec | Tests |
|---|---|---|
| Size | mean 1,283 words; none over 1,875 | mean 226 lines |
| Tokens to write | mean 249k, median 188k, max 1.16M (sphinx-10673) | mean 165k, median 140k, max 429k |
| Notional cost | mean $0.22 | mean $0.19 |

Writing one spec cost about as many tokens as 2.4 runs in N, and one test suite about 1.6 runs.

### By repository and artifact size
- **By repository:** per repository, S's token ratio to N ranges from 0.92 (sympy, 15 tasks) to 1.55 (seaborn, 1 task). Django, with 27 tasks, is at 0.99. T is above 1 in every repository.
- **By spec size:** longer specs went with slightly lower S/N token ratios (Spearman ρ = −0.25, p = 0.03, 71 tasks, not corrected).
- **By test-suite size:** the size of the tests artifact was unrelated to T's ratio (ρ = 0.09).

## Interpretation
On these tasks the agent already reads little code: about 1.1 to 1.3 source files and 7,000 characters per run, in targeted slices found with Grep. Each prompt names the directories involved, and the issue usually names the function. A spec can't shorten a search that is already short. The agent mostly searched it like source code and then read the same source anyway.

The tests artifact gave the agent something extra to read and run, and it did both. That made T the most expensive condition, with no gain in success. The prior data (`prior_data.md`) set the ceiling for any saving at about 11% of N's tokens, and none of that potential saving appeared.

## Limits
- **One artifact per task.** The artifacts were written by the same model that reads them. Better specs might be used differently (§6).
- **Named directories.** The directory line in every prompt might have removed the search a spec could save. A follow-up without it found no extra search: the agent used 0.95 times N's tokens (`headroom.md`).
- **Contamination.** SWE-bench Verified tasks predate the model's training. This may shrink every condition's need to read code alike.
- **Staleness.** Break-even assumes the artifact never goes stale, so it is optimistic.
- **Reading measure.** `reading.py` counts some output of Python programs as source, and some reads of paths with `pytest` in them as test runs (26% of runs have one or both). With both corrected, the source ratios to N are S 1.08, T 0.92 and ST 1.05 (all Holm-adjusted p ≥ 0.13), so no conclusion changes (`analysis/sensitivity.py`).
- **Follow-up plan.** `prereg/headroom.md` was committed together with the follow-up's results, so git does not show that it came first.
