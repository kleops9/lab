# Pre-registration: do specs and tests written beforehand make coding agents use fewer tokens?

Status: FROZEN, 2026-11-10, after the pilot (§7) and before any main-run data. Drafted 2026-11-09. Any later change is reported as a deviation, with its date and reason. Frozen files (sha256):

| File | sha256 |
|---|---|
| `config.toml` | `fd4e6ddbd5e9966aeee1fbd74b0a886cf22ac32f3476a1ca5db15b4852d20438` |
| `prompts/base.md` | `533434e2d0a2f32bb170ee54b5c43c1a2a7c1abbfcea97cb0b118fb95d0974d7` |
| `prompts/N.md` | `06f50df0a0fd987927f7e51db7372f5fec40cc482eb758eb25fde3b4e2055d99` |
| `prompts/S.md` | `44f4fa224640cfb2fc79217b1766589b943a2d164dc0876edd8bf147a5f5cfaa` |
| `prompts/T.md` | `ca8fb28fc5dead75dcba8bb4daa3a32417f22900c3f5733c94a3fe879a104999` |
| `prompts/ST.md` | `b9f05a2801442c80f8ae1aa25c2cbaabbd81941b6f01a779746cdb4a2910c0cb` |
| `prompts/gen_spec.md` | `0717ef534e719960baff6183bfc9c80ec4d648a27eb22e83a35572a2cff9476f` |
| `prompts/gen_tests.md` | `edf28af371c1556ce9bc82f963e3cac02ff06846c8679c5db75394ce3a42b904` |
| `prompts/gen_tests_retry.md` | `5c3b1b70a35012eec2f354a4db8a242860b0ed7fff33be0dd306a316ad09e868` |

## 1. Question
If a spec or a suite of characterization tests for the code exists before a task starts, does a coding agent read less of the source code, use fewer tokens to resolve the task, and still succeed as often?

The artifacts are written once, in sessions that never see the task, and the task run only reads them. So the question is whether they pay for themselves over later tasks. Writing them in the same session as the change, as conditions B and C of characterisation-tests did, cost 2.6 to 3 times the tokens of plain coding (§8).

## 2. Hypotheses
Each treatment condition (S, T, ST) is compared with N.
- **H1 (reading).** The agent reads less source code: fewer characters of tool output from reading source files, searching and listing (`analysis/reading.py`).
- **H2 (tokens).** Total tokens per run differ from N. The test is two-sided. The artifact itself costs tokens every time it is read, and every later model call sends it again, so it can raise the total as well as lower it (§8).
- **H3 (success).** Task success is no more than 5 percentage points below N (non-inferiority).
- **Exploratory, not confirmatory.**
  - ST compared with S and with T: do the two artifacts add up?
  - Model calls (replies), turns, notional cost, wall time.
  - How often the agent opens the artifact, and how much of it it reads.
  - Break-even: how many tasks one artifact must serve before its writing cost is paid back (§5).
  - Regressions on the broader hidden suite, and whether the provided tests still pass after the change.
  - Effects by repository, and by artifact size.

## 3. Design
- **Tasks.** The 71 main and 10 pilot tasks of the characterisation-tests *complex* set, unchanged: SWE-bench Verified tasks rated "1-4 hours" or ">4 hours", or "15 min – 1 hour" with a gold patch of at least 30 source lines or 2 source files, from 9 Python repositories, matplotlib excluded. `tasks/complex` links to that study's frozen `tasks/complex` (task list, dataset, regression baselines), and its gold checks and baselines carry over.
- **Coverage level.** In every run, the test modules the task's reference test patch touches are deleted, as at characterisation-tests' *removed* level. This makes the provided tests in T and ST the only tests of that behaviour in the repository, as in code with weak coverage.
- **Directories.** For each task, *its directories* are the directories of the source files the gold patch changes (`task_dirs` in `scripts/common.py`). Every condition's prompt names them ("The code involved is in …"). The artifacts cover the same directories, so they add no hint about where the change goes beyond what N gets.
- **Artifacts.** Two per task, each written by `scripts/make_artifacts.py` in a fresh Claude Code session (same model, same restricted workspace) that never sees the issue.
  - *Spec* (`prompts/gen_spec.md`): `SPEC.md` describing the modules in the task's directories, how they fit together, who calls them, the behaviour callers rely on, and how to run their tests. At most 1,500 words is requested. Other edits are undone.
  - *Tests* (`prompts/gen_tests.md`): `test_characterization*` files that pin down the current behaviour of that code. At most 400 lines is requested. The harness runs them on the unchanged code. If they fail, the session gets the output once (`prompts/gen_tests_retry.md`). Test modules that still fail are dropped. A task whose tests artifact ends up empty gets one fresh attempt, and if that also fails, the task is dropped from all conditions and listed here.
  - One artifact of each kind per task, fixed before the task runs and shared by all its runs. Their writing cost (tokens, replies) is recorded.
- **Conditions.** All share `prompts/base.md`, one Claude Code call, and a 60-turn limit, and differ only in what is in the workspace and one or two sentences in the prompt.
  - **N:** no artifact. Same method sentence as characterisation-tests' condition A.
  - **S:** `SPEC.md` at the repository root. The prompt says it describes this code and to use it to find one's way around.
  - **T:** the characterization tests, in place. The prompt names them, says they pin down the current behaviour, and that they can be run to check the change.
  - **ST:** both.
  - The prompt has to point at the artifacts: in characterisation-tests, condition A read a test file in 1% of runs even when the module's tests were present (§8).
  - The artifacts are part of the base commit, so they never show up in the agent's patch.
- **Repeats.** 3 runs per cell: 71 × 4 × 3 = 852 runs, plus 142 artifact sessions.
- **Agent and isolation.** As in characterisation-tests: Claude Code at one fixed version (`2.1.301`) with `claude-sonnet-5-5`, headless. The agent can only read and edit workspace files and run `./t` in a network-less container, and git history is replaced by one base commit.
- **Run order.** Task by task (one image at a time), with conditions and repeats shuffled within a task by a seed derived from `design.seed` and the task.

## 4. Outcomes
- **Total tokens** (primary, H2): input + cache-write + cache-read + output tokens, summed over the run's result events. This is the volume the model processes, which is what "consumes fewer tokens" means here. Cache reads dominate it, and they are billed at a tenth of the input price, so notional cost is reported alongside as a secondary outcome.
- **Source code read** (primary, H1): characters of tool output from Read calls on files that are neither tests nor artifacts, from Grep and Glob, and from shell commands that read or list files without naming an artifact. Also reported: distinct source files read, and a carried estimate that weights each output by the model calls that follow it (`analysis/reading.py`).
- **Task success** (primary, H3): all of SWE-bench's FAIL_TO_PASS tests pass. Only non-test source changes are graded, and `SPEC.md` and `test_characterization*` files are left out, as in characterisation-tests.
- **Secondary.**
  - Replies (model calls) and turns (tool round trips).
  - Notional cost in USD, as Claude Code reports it.
  - Wall time.
  - Share of runs that hit the turn limit.
- **Artifact use** (S, T, ST):
  - whether the agent read the spec, and how many characters of it;
  - whether it read or ran the provided tests;
  - whether it edited an artifact;
  - whether the provided tests pass on the final code.
- **Regression** (exploratory): the characterisation-tests broader hidden suite and its frozen baselines (`scripts/regress.py`, unchanged).
- **Artifact cost:** tokens, replies and notional cost of each artifact session, and the artifact's size (words, lines).

## 5. Analysis
- **H2.** Linear mixed model `log(total_tokens) ~ condition + (1 | task)`, with N as the reference. Contrasts S − N, T − N and ST − N, reported as ratios of geometric means with 95% CIs. Holm correction across the three, α = 0.05.
- **H1.** The same model for `log(1 + source characters read)`, with the same contrasts and correction.
- **H3.** Mixed logistic model `resolved ~ condition + (1 | task)`, fitted as in characterisation-tests (`glmm.py`, adaptive Gauss–Hermite quadrature). For each treatment, the population-averaged difference from N, with a one-sided 95% lower bound by the delta method. Non-inferior if the bound is above −5 points.
- **Robustness.** Per-task Wilcoxon signed-rank test of mean log tokens, each treatment against N.
- **Break-even.** For each task and artifact kind, k = (tokens to write the artifact) / (N's mean tokens − the condition's mean tokens). This is the number of tasks one artifact must serve to pay for itself. It is reported as a median across tasks, with the share of tasks where the artifact saves nothing (k undefined). It assumes the artifact stays correct across those tasks, which this design does not test.
- **Missing runs.** Runs that crash, hit an environment error or stop at a Claude usage limit are re-run, not counted. Re-runs are reported per condition.
- **Contamination.** SWE-bench Verified tasks predate the model's training cutoff. This is a limitation shared with characterisation-tests, and it may shrink the need to read code in every condition alike.

## 6. Threats to validity
- **One artifact per task.** Artifact quality varies, and with one artifact per task that variation is folded into the task effect. Effects are estimates for artifacts this model writes, not for good specs in general.
- **Scope.** The artifacts cover only the task's directories, which a real project's documentation would not single out. The prompt names those directories in every condition to remove that hint. This also makes N cheaper than an agent with no hint at all, so savings found here are conservative.
- **Same model writes and reads.** The artifacts may suit their reader better than human-written ones would.
- **Tokens versus cost.** Prompt caching makes re-sent context cheap. A treatment can lower tokens and leave cost almost unchanged, or the reverse. Both are reported.
- **Staleness.** In real use an artifact goes stale as the code changes. Break-even assumes it does not.

## 7. Pilot (excluded from confirmatory analysis)
- **Pilot:** the 10 pilot tasks (all Django), with artifacts written for each (20 sessions), and conditions N, S, T and ST at 2 runs per cell (80 runs).
- **What it can change, before freezing:**
  - *Artifact size.* If more than a quarter of the specs or test suites exceed the requested size by more than 25%, a shortening step is added to `make_artifacts.py`.
  - *Fidelity.* If agents open the artifact in fewer than half the S or T runs, the condition's sentence is revised once and that condition's pilot runs are repeated.
  - *Tests artifact.* If more than 2 of 10 tasks end with an empty tests artifact, the tests prompt is revised.
  - *Harness faults.* Any fault found is fixed, and the affected pilot runs are re-run.
  - *Schedule.* Usage per run and per artifact session, which sets the main-run schedule.
- **What it does not change:** the hypotheses, outcomes and analysis above, and the sample (all 71 main tasks).

### Pilot history
- **Pilot 1** (2026-11-09 to 11-10, 20 artifact sessions and 80 runs): see `results/pilot_findings.md`.
  - All artifacts were written on the first attempt, within the size rule.
  - The agent opened `SPEC.md` in 3 of the 40 S and ST runs. It read the provided tests in 4 of 40 runs and ran them in 29.
  - No condition differed from N in tokens (S 0.95, T 1.09, ST 1.10, all CIs spanning 1).
  - The fidelity rule was triggered.
- **Change made because of pilot 1** (2026-11-10, decided by the author): the S, T and ST sentences now say to read the artifact before exploring the code. The study asks whether a spec or tests, once read, reduce source reading and tokens, and an optional artifact the agent ignores cannot answer that.
- **Pilot 2** (2026-11-10): S, T and ST rerun with the revised sentences and the same artifacts (60 runs). N's 20 runs are kept. Pilot 1's S, T and ST runs are archived in `runs_pilot1/` and are not analysed. See `results/pilot_findings.md`.
  - The agent opened `SPEC.md` in 10 of 20 S runs and 15 of 20 ST runs, mostly with a Grep (20 of 25 runs that opened it). It read the provided tests in 18 of 20 T runs. So the fidelity rule is met for every condition.
  - Token ratios to N: S 1.08 (0.81–1.43), T 1.32 (0.99–1.75), ST 1.16 (0.87–1.53). Source characters read: S 0.91, T 1.06, ST 0.97, all CIs spanning 1.
  - Resolved: N 85%, S 90%, T 90%, ST 80%.
  - The residual SD of log tokens is 0.46, so the smallest detectable change in the main run is about 20% rather than 14% (§8).
  - No further change is called for by the rules above.
- **Freeze** (2026-11-10, decided by the author): the main run goes ahead as designed. `scripts/main_chain.sh` runs it task by task (artifacts, 12 runs with grading, then the image is deleted), and grading runs inline. This is a harness change that leaves the design untouched.

## 8. Prior evidence
From the characterisation-tests main run (the same model on the same tasks), re-analysed with `analysis/prior_data.py`. Details are in [results/prior_data.md](../results/prior_data.md).
- **Where plain coding's tokens go.** About 85% of a run's tokens are the prompt and conversation re-sent on every model call. Source code the agent read, carried through the calls after it, is about 11%. Log tokens correlate 0.93 with the number of model calls.
  - So less reading saves tokens mainly if it also means fewer calls. Even dropping all source reading, with no change in calls, would save about 11%.
  - A 1,500-word spec read once, early in a run of median length, adds roughly 2,000 tokens to each later call, about 15% of the run.
- **Tests in the repository are ignored.** At *present*, A read a test file in 1% of runs, and its tokens per task were the same as at *removed* (median per-task ratio 1.00).
- **Writing the artifacts in the same session costs more.** Median tokens per run were 81k for A, 233k for B (tests first) and 258k for C (spec and tests first).
- **Power.** The SD of a per-task paired difference in mean log tokens (3 runs against 3) is 0.39. With 71 tasks, Holm over three contrasts, and 80% power, the smallest detectable change in tokens is about 14% (18% with 40 tasks).
