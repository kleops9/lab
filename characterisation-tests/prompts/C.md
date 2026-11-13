Method: spec first, then characterization tests. The work has two phases and this is phase 1.

Phase 1 (now): do not change any source code yet.
1. Write `SPEC.md` at the repository root with: the required behaviour after the change, acceptance criteria, behaviour that must not change, and constraints (public API, compatibility). Base it only on the issue and the code.
2. Write characterization tests that pin down the current behaviour of the code you expect to touch, covering the "must not change" items in your spec. Characterization tests record what the code does today, not what the issue asks for, so every one of them must pass against the unchanged code. Put them in new test files whose names start with `test_characterization`, placed where the project's test runner finds them. If they need supporting files (for example a Django test app with its own models), put everything in a new directory whose name starts with `test_characterization`. Do not edit existing test files.
3. Run them and make sure they all pass, then stop. You will be asked to make the change afterwards.
