# Pilot findings

The pilot covered the 10 pilot tasks (all Django). It ran in two rounds:
- **Pilot 1** (2026-11-09 17:07 to 11-10 05:17): 20 artifact sessions, then conditions N, S, T and ST at 2 runs each (80 runs).
- **Pilot 2** (2026-11-10): S, T and ST rerun with revised prompts and the same artifacts (60 runs).

N's 20 runs from pilot 1 are kept, and pilot 1's S, T and ST runs are archived in `runs_pilot1/`. All 140 runs finished, with no crashes, environment errors, usage-limit stops or paths outside the workspace. The pilot is excluded from the confirmatory analysis. With 20 runs per condition on one repository, none of its contrasts is meant to be read as an effect. Pilot 2's numbers come from `analysis/collect.py` and `analysis/pilot.py`.

## Artifacts
All 20 sessions succeeded on the first attempt.

| | Spec | Tests |
|---|---|---|
| Size | 927–1,672 words (mean 1,332; asked ≤ 1,500) | 185–308 lines (mean 240; asked ≤ 400) |
| Gate | – | 10/10 passed on the first try, none dropped |
| Tokens to write | mean 185k (51k–495k) | mean 115k (55k–211k) |
| Notional cost | mean $0.20 | mean $0.17 |

Writing one spec cost about as many tokens as 1.4 task runs in N, and writing one test suite about 0.9 runs. One spec, at 1,672 words, is 11% over the requested size. The size rule (add a shortening step if over a quarter of artifacts exceed the size by 25%) is not triggered.

## Pilot 1: the agent ignored the artifacts
The prompts named the artifacts and said to use them. Even so, the agent opened `SPEC.md` in 3 of the 40 runs that had it, and read the provided tests in 4 of 40. It did run those tests in 29 of 40 runs, as a check.

Instead, it went straight from the issue and the named directories to Grep and a targeted Read of the source. No condition differed from N in tokens: the ratios were S 0.95, T 1.09 and ST 1.10, and every CI spanned 1. An artifact the agent doesn't read can't answer the question, so the fidelity rule (§7 of the pre-registration) was triggered.

On 2026-11-10 the author chose to change the S, T and ST sentences so that they say to read the artifact before exploring the code.

## Pilot 2: told to read first, the agent reads the artifacts and uses more tokens
### Artifact use
| | S | T | ST |
|---|---|---|---|
| Opened `SPEC.md` | 10/20 | – | 15/20 |
| …as its first tool call | 6/20 | – | 6/20 |
| Read the provided tests | – | 18/20 | 2/20 |
| Ran the provided tests | – | 17/20 | 15/20 |
| Provided tests pass on the final code | – | 20/20 | 20/20 |
| Edited an artifact | 0/20 | 2/20 | 2/20 |
| Artifact characters read, median of runs that opened one | 1,962 | 825 | 1,111 |

The fidelity rule (fewer than half of runs open the artifact) is now met for every condition, but only just for S, at 10 of 20.

"Opened" mostly means a keyword search, not reading. Of the 25 S and ST runs that touched `SPEC.md`:
- 20 only ran Grep on it;
- 5 read the whole file (three of them on the same task).

The specs average 12,300 characters, and runs that opened one took in a median of about 2,000 of them. In ST the agent took the spec and ran the tests, and read the tests in only 2 runs.

### Task runs
| | N | S | T | ST |
|---|---|---|---|---|
| Mean tokens | 129k | 126k | 137k | 138k |
| Median tokens | 74k | 110k | 138k | 118k |
| Ratio to N, tokens (mixed model, 95% CI) | – | 1.08 (0.81–1.43) | 1.32 (0.99–1.75) | 1.16 (0.87–1.53) |
| Model calls | 9.3 | 8.9 | 9.6 | 9.5 |
| Source chars read | 9,185 | 8,074 | 9,122 | 8,740 |
| Source chars read, ratio to N | – | 0.91 (0.77–1.07) | 1.06 (0.90–1.25) | 0.97 (0.82–1.15) |
| Source files read | 1.5 | 1.5 | 1.5 | 1.7 |
| Carried tokens: source | 24.0k | 18.4k | 20.1k | 22.0k |
| Carried tokens: artifact | – | 6.8k | 7.9k | 5.0k |
| Resolved | 85% | 90% | 90% | 80% |
| Regression (broader suite) | 5% | 15% | 10% | 15% |
| Notional cost per run | $0.087 | $0.089 | $0.100 | $0.094 |
| Notional cost, ratio to N | – | 1.07 (0.90–1.27) | 1.24 (1.04–1.47) | 1.15 (0.97–1.36) |

None of the token contrasts excludes 1, but all three point upward, and T comes close (p = 0.06; its cost ratio excludes 1). Per task, the token ratio to N ranges from 0.35 to 3.57.

Reading the artifact did not replace reading code:
- Source characters read barely moved: S read 9% less than N, with a CI spanning 1.
- S runs that opened the spec read more source than S runs that didn't (8,718 against 7,431 characters).
- What source reading S did save in carried tokens (about 5.6k) was offset by the spec it carried (about 6.8k).
- T added a tests file to the context, plus about one more test run per run, than N.

Resolution doesn't separate the conditions: 16 to 18 of 20 runs resolved in each. Regressions on the broader suite were 1 in N against 2 or 3 in each treatment. These are small numbers, and the main run's regression analysis is exploratory.

**Break-even.** S used fewer tokens than N on 3 of 10 tasks, and so did T. On the other 7 tasks the artifact never pays back what it cost to write. On those 3, the saving is in the range of the run-to-run noise.

**Noise.** The residual SD of log tokens is 0.46, against characterisation-tests' 0.31. If it holds in the main run, the smallest detectable change with 71 tasks is about 20%, not the 14% in the pre-registration (§8).

## Why this was expected
The prior data (`prior_data.md`) predicted this result. On these tasks the agent reads about 1.5 source files, in targeted slices. Source reading carried through the run is about 11% of N's tokens, so a spec can save at most that much. In return, it costs a tool call and stays in the context for every call after it. The named directories and the issue already tell the agent where to look, so the spec has little left to shorten.

## Decision before freezing
Under the pre-registration's rules, the pilot's only remaining check is passed: fidelity is met for S, T and ST. The single fidelity revision has been used, and nothing else in §7 calls for a change. So the next step, as registered, is to freeze `config.toml` and `prompts/`, then run the main study: 142 artifact sessions and 852 runs. That run would have about 20% detectable change, and the pilot points towards "no saving, possibly a cost".

Other options are deviations, or follow-ups once the main run is done:
1. **Freeze and run as registered.** This answers the question as asked, for code the agent has already been pointed to. Grading is the bottleneck: at about 10 minutes per run, 852 runs would take about 6 days.
2. **Add a follow-up without the directory line.** Specs might pay off when the agent has to find the code itself. The directory hint gives every condition that head start, so it caps what a spec can save. This would be a separate, separately registered comparison. Its artifacts would have to cover more than the task's directories, or they would give away the location.
3. **Shrink the main run,** for example dropping ST. In the pilot, ST behaved like S plus running the tests. This lowers the cost but answers less of the original question.
