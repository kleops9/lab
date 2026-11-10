# Prior evidence from characterisation-tests

Before any run of this study: what the characterisation-tests main run (1,068 runs, `claude-sonnet-5-5`, the same 71 complex tasks) says about tokens and code reading. Produced by `analysis/prior_data.py`, which applies this study's reading measure (`analysis/reading.py`) to that study's transcripts. It uses no Claude usage and writes `prior_runs.csv` beside this file.

## Agents read little code on these tasks
Means per run:

| Level | Condition | Total tokens | Model calls | Source chars read | Source files read | Test files read |
|---|---|---|---|---|---|---|
| present | A | 103,154 | 7.9 | 6,425 | 1.2 | 0.0 |
| present | B | 248,155 | 14.4 | 8,342 | 1.0 | 0.2 |
| removed | A | 103,447 | 7.9 | 6,510 | 1.2 | 0.0 |
| removed | A′ | 151,483 | 10.2 | 9,519 | 1.3 | 0.0 |
| removed | B | 272,522 | 15.4 | 8,717 | 0.9 | 0.1 |
| removed | C | 317,651 | 16.3 | 9,906 | 1.2 | 0.1 |

A typical run reads about one source file, in targeted slices (`Read` with an offset, `grep -n`), about 6,500 characters (roughly 2,000 tokens). The issue text and SWE-bench's localized fixes leave little to explore.

## Tokens follow model calls, not reading
Condition A at *removed*, 213 runs, mean share of each run's tokens:

| Where the tokens go | Share |
|---|---|
| Prompt, tool definitions and earlier turns, re-sent on every call | 84.5% |
| Tool output from reading source, carried through later calls | 11.4% |
| Test runs, edits and other tool output | 1.5% |
| Output | 2.7% |

Log tokens correlate 0.93 with the number of model calls, and 0.71 with source characters read. Reading matters mostly because each read is one more call and stays in the context for the rest of the run. With the number of calls unchanged, removing all source reading would save about 11%. Anything the agent reads instead, such as a spec, is carried the same way: a 1,500-word spec read early in a median run adds about 15%.

## Tests in the repository change nothing unless the agent is told
On the 36 tasks run at both levels, condition A with the module's tests present against removed:

| | Removed | Present | Median per-task ratio |
|---|---|---|---|
| Total tokens | 85,063 | 103,154 | 1.00 |
| Model calls | 7.0 | 7.9 | 1.00 |
| Source chars read | 5,409 | 6,425 | 1.03 |

A read a test file in 1% of runs at *present*. This is why this study's prompts point at the artifacts.

## Writing tests or a spec in the same session costs more
Median tokens per run: A 81k, A′ 119k, B (characterization tests first) 233k, C (spec and tests first) 258k. Writing the artifacts in the same session as the change cannot save tokens on that task. The open question is whether they save tokens on later tasks, once written.

## Noise and power
On log total tokens for condition A, the within-task SD is 0.31 and the between-task SD is 0.59. The SD of a per-task paired difference (3 runs against 3, tests present against removed, two settings that should not differ) is 0.39. With Holm across three contrasts and 80% power, the smallest detectable change is about 14% with 71 tasks and 18% with 40.
