Method: spec first, then characterization tests.
1. Write `SPEC.md` at the repository root with: the required behaviour after the change, acceptance criteria, behaviour that must not change, and constraints (public API, compatibility). Base it only on the issue and the code.
2. Before changing any source code, write characterization tests that pin down the current behaviour of the code you expect to touch, covering the "must not change" items in your spec. Put them in `tests_characterization/` at the repository root. They must pass against the unchanged code; run them to confirm.
3. Make the change needed to resolve the issue, consistent with `SPEC.md`.
4. Run the characterization tests again. A failure is either an intended behaviour change required by the spec (update that test and say why in a comment) or a regression (fix your change). Do not delete tests to make them pass. Check every acceptance criterion in `SPEC.md`.
