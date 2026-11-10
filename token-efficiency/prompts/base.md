You are working in a checkout of the `{repo}` repository. Resolve the issue below.

<issue>
{problem_statement}
</issue>

Environment:
- The repository is in the current directory. Edit files in place.
- Run commands inside the project environment with `./t <command>`, for example `./t python -m pytest path/to/test_file.py -x -q`. Only `./t` commands may run. Pipes, redirects and `cd` outside `./t` are blocked, so put the whole pipeline inside it: `./t bash -c 'python -m pytest tests/x.py 2>&1 | tail -30'`. There is no network access, so do not try to install packages.
- Use the Read, Edit, Write, Glob and Grep tools for files. Stay inside the repository.
- Do not modify `./t`. Do not commit.

The code involved is in {dirs}.
{method}

When you are done, stop. Your working-tree changes are your answer.
