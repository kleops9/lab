# Headroom check: without the directory hint

**Result: little room.** Without the line naming the code's directories, the agent did not read more or use more tokens. It used slightly fewer (ratio 0.95, 95% CI 0.89–1.02). Under the decision rule fixed beforehand in `prereg/headroom.md` (≤ 1.10), there is little for a spec to save on these tasks, even when the agent has to find the code itself. The issue text already locates it.

The numbers come from `analysis/headroom.py` on `results/runs.csv`. N0 (N's prompt without the directory line) ran 213 times, 3 per main task, between 2026-11-14 20:10 and 11-15 04:26. It is compared with the main study's 213 N runs.
- No run stopped at a usage limit, crashed or hit the turn limit.
- 3 runs had `tests_crashed`, all on django-10554, as in every other condition.
- One run referred to a path outside its workspace: a mistyped `Edit` path, which was refused because the file does not exist. The agent then edited the right file.

## N0 against N
| | N (directories named) | N0 (not named) | Ratio N0/N (mixed model, 95% CI) |
|---|---|---|---|
| Mean tokens | 105k | 100k | 0.95 (0.89–1.02) |
| Median tokens | 84k | 81k | – |
| Source characters read | 6,970 | 6,330 | 0.93 (0.87–1.00) |
| Distinct source files read | 1.10 | 1.05 | 0.99 (0.94–1.04) |
| Carried source tokens | 15.3k | 13.8k | 0.90 (0.82–0.99) |
| Carried source share of tokens | 12.2% | 11.4% | – |
| Replies | 7.9 | 7.7 | 0.97 (0.92–1.03) |
| Notional cost | $0.076 | $0.071 | 0.97 (0.93–1.00) |
| Resolved | 53.1% | 54.5% | – |

Per task, N0 used more tokens than N on 30 of 71 tasks (median ratio 0.98, range 0.33–1.52). That is the spread expected from run-to-run noise alone, with no task showing a large search cost.

## How the agent finds the code
Without the hint:
- 198 of 213 runs began with a `Grep`, and 129 of those searched for a name that appears in the issue text;
- the median run made 3 tool calls before its first edit.

Most issues in this set name the function, class or error message involved. So a first search usually lands on the code, and the directory line adds nothing. If anything, naming the directories made the agent read slightly more: 7% more source characters, and 10% more carried source tokens.

## What this means for experiment 3
The main study's limit, that the directory line might have hidden a saving, does not hold on these tasks. Even with no hint, a pointer to the code (the directory line) saved nothing. So a spec, whose main use would be the same pointing, has nothing to save here.

A spec could only pay off on tasks where finding or understanding the code takes real search, which these SWE-bench issues don't need:
- issues that describe a symptom without naming the code;
- changes that span many modules;
- larger features.

Testing that would need a different task set, not the same tasks without the hint.
