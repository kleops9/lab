Method: characterization tests first.
1. Before changing any source code, write characterization tests that pin down the current behaviour of the code you expect to touch: its normal paths, edge cases, and how its callers use it. Put them in new test files whose names start with `test_characterization`, placed where the project's test runner finds them. Do not edit existing test files. The tests must pass against the unchanged code; run them to confirm.
2. Make the change needed to resolve the issue.
3. Run the characterization tests again. A failure is either an intended behaviour change required by the issue (update that test and say why in a comment) or a regression (fix your change). Do not delete tests to make them pass.
