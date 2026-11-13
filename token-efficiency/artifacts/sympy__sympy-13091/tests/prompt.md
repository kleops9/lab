You are working in a checkout of the `sympy/sympy` repository. Write characterization tests for the code in `sympy/core/`, `sympy/geometry/`, `sympy/physics/optics/`, `sympy/physics/vector/`, `sympy/polys/`, `sympy/polys/agca/`, `sympy/polys/domains/`, `sympy/tensor/array/` and `sympy/utilities/`.

Developers and coding agents will use them to learn how this code behaves and to check their changes. Pin down its current behaviour: the main public classes and functions, their normal paths and edge cases, and how other code uses them. Characterization tests record what the code does today, so every one of them must pass against the current code.

Put them in new test files whose names start with `test_characterization`, placed where the project's test runner finds them. If they need supporting files (for example a Django test app with its own models), put everything in a new directory whose name starts with `test_characterization`. Do not change any existing file. Keep them under 400 lines in total. Run them and make sure they all pass.

Environment:
- The repository is in the current directory.
- Run commands inside the project environment with `./t <command>`, for example `./t python -m pytest path/to/test_file.py -x -q`. Only `./t` commands may run. Pipes, redirects and `cd` outside `./t` are blocked, so put the whole pipeline inside it: `./t bash -c 'python -m pytest tests/x.py 2>&1 | tail -30'`. There is no network access, so do not try to install packages.
- Use the Read, Edit, Write, Glob and Grep tools for files. Stay inside the repository.
- Do not modify `./t`. Do not commit.

When you are done, stop.
