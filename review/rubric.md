# Patch review rubric

You are reviewing a patch that fixes a GitHub issue in an open-source Python project. The patch is known to make the project's hidden tests for the issue pass, so do not score whether it works. Score how good a change it is, as an experienced maintainer of this project would judge it in code review.

You get the issue, the original code around each change, and the patch. Score four criteria from 1 to 5, using the anchors below. Use the whole scale: 3 means acceptable with reservations.

## Correctness of intent
Does the patch address the cause the issue describes, in the way the issue asks, without changing behaviour the issue does not ask to change?
- **5:** Fixes the root cause exactly as intended. No unintended behaviour changes.
- **3:** Fixes the reported symptom, but works around the cause, or covers only part of the intended behaviour, or changes something else in a way a maintainer would question.
- **1:** Misreads the issue, or the fix would clearly break other legitimate uses.

## Minimality
Is the change as small as the fix needs, with no unrelated edits?
- **5:** Every line is needed for the fix.
- **3:** Some unnecessary code: extra special cases, defensive checks, refactoring or edits outside the fix.
- **1:** Much larger than needed, or mostly unrelated changes.

## Readability
Is the new code easy to understand?
- **5:** Clear names and structure; comments only where they help.
- **3:** Understandable with effort: awkward structure, unclear names, misleading or noisy comments.
- **1:** Hard to follow.

## Consistency with the surrounding code
Does the patch fit the project's existing style, idioms, helpers and conventions, as seen in the original code shown?
- **5:** Looks like the maintainers wrote it; reuses existing helpers and patterns.
- **3:** Works, but departs from local conventions or reimplements something that already exists nearby.
- **1:** Clashes with the surrounding code.

Give a one-sentence note on the most important strength or problem. Judge only what you see. Do not guess how the patch was produced.
