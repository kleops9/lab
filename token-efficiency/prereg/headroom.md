# Follow-up plan: headroom check without the directory hint

Status: written 2026-11-14, before any headroom run. This is an exploratory follow-up to the main study, not part of its confirmatory analysis, and it leaves the frozen files (`preregistration.md`) unchanged.

## Question
In the main study, every prompt named the directories of the code involved. A spec cannot shorten a search the prompt has already done, so the main study left one case untested: an agent that has to find the code itself (`main_findings.md`, Limits).

This check asks whether that case has anything to save. If the agent, without the directory line, reads much more code and uses many more tokens, a spec has room to help, and a full experiment 3 is worth running. If not, the issue text alone already points the agent to the code, and a spec can't save much there either.

The directory line is a one-line, always-correct pointer to the code. So the gap between N0 and N is also a rough ceiling on what a pointer to the code could save on these tasks.

## Design
- **Condition N0.** N's prompt (`prompts/base.md` and `prompts/N.md`) with the line "The code involved is in …" removed by `scripts/run.py` (`NO_DIRS`). `prompts/N0.md` is a copy of `N.md`.
- **Same everything else as N.** The 71 main tasks, the *removed* level, `claude-sonnet-5-5`, CLI 2.1.301 and the 60-turn limit. 3 runs per task, for 213 runs in all.
- **Comparison.** Against the main study's 213 N runs.
- **Grading.** SWE-bench FAIL_TO_PASS and PASS_TO_PASS only (`run.py --no-regress`). The broader regression suite is skipped, because it took most of the main run's four days.
- **Commands.** `run.py --split headroom`, task by task (`scripts/headroom_chain.sh`). Runs are stored under `runs/<task>__N0__r<k>`, with `split: headroom` in `meta.json`, so the confirmatory analysis (`analysis/main.py`, split `main`) never sees them.

## Measures
All are per run, from `analysis/collect.py` and `analysis/reading.py` as in the main study:
- **Source characters read (primary).** Ratio of geometric means N0/N, from `log(1 + chars) ~ condition + (1 | task)`.
- **Total tokens (primary).** The same model on `log(tokens)`.
- **Secondary:**
  - distinct source files read;
  - carried source tokens, and their share of total tokens (N: mean 12%);
  - replies;
  - notional cost;
  - task success (SWE-bench).
- **Per task.** The N0/N ratio of mean log tokens, and on how many tasks N0 is higher.

## Decision rule (fixed before the data)
On the total-token ratio N0/N:
- **≥ 1.25, with a 95% CI that excludes 1:** room for a spec. Plan a full experiment 3 without the directory line, with artifacts that cover the whole package so they don't give away the location.
- **≤ 1.10:** little room. The issue already locates the code, and an experiment 3 on these tasks would most likely repeat the main study's null result. Larger tasks would be needed instead.
- **Between 1.10 and 1.25:** unclear. Report the numbers and decide with the source-reading ratio and the carried-source share.

## Limits
- **Not concurrent with N.** N0 runs a few days after the main study's N runs. The model, CLI version, images and tasks are the same, but service-side changes can't be ruled out.
- **Not randomised against N.**
- **Success is not the main question.** A drop in success without the hint would be reported, but this check is about how much there is to save.
