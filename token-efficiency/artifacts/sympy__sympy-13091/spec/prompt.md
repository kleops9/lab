You are working in a checkout of the `sympy/sympy` repository. Write a specification of the code in `sympy/core/`, `sympy/geometry/`, `sympy/physics/optics/`, `sympy/physics/vector/`, `sympy/polys/`, `sympy/polys/agca/`, `sympy/polys/domains/`, `sympy/tensor/array/` and `sympy/utilities/`.

Developers and coding agents will read it before they change this code, instead of reading all of the source. Write it to `SPEC.md` at the repository root. Cover:
- what each module in these directories is for, and its main classes and functions, with file paths;
- how they fit together, and what calls them from inside and outside these directories;
- the behaviour callers rely on: inputs, outputs, defaults, errors, edge cases and invariants;
- how to run the tests for this code.

Describe the code as it is now. Keep it under 1,500 words. Do not change any other file.

Environment:
- The repository is in the current directory.
- Run commands inside the project environment with `./t <command>`, for example `./t python -c 'import x'`. Only `./t` commands may run. Pipes, redirects and `cd` outside `./t` are blocked, so put the whole pipeline inside it: `./t bash -c 'python -m pytest tests/x.py 2>&1 | tail -30'`. There is no network access, so do not try to install packages.
- Use the Read, Edit, Write, Glob and Grep tools for files. Stay inside the repository.
- Do not modify `./t`. Do not commit.

When you are done, stop.
