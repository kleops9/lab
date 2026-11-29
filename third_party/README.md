# Third-party material

This repository contains parts of other projects, which stay under their own licences and belong to their authors. They are not covered by any licence for the rest of this repository. The licence texts are in [licenses](licenses/).

**Where it is**
- `characterisation-tests/tasks/*/dataset.jsonl`: task rows from [SWE-bench Verified](https://openai.com/index/introducing-swe-bench-verified/): issue texts, discussion and patches from the projects below, as collected by SWE-bench.
- `characterisation-tests/tasks/*/baselines/`: names of the projects' tests.
- `characterisation-tests/review/packets/`: issue texts, patches the agent wrote, and the original code around each change.
- `token-efficiency/artifacts/`: specifications and tests that the agent wrote about the projects' code, and session transcripts, which quote that code.

| Project | Licence |
|---|---|
| [Astropy](https://github.com/astropy/astropy) | BSD-3-Clause |
| [Django](https://github.com/django/django) | BSD-3-Clause |
| [pylint](https://github.com/pylint-dev/pylint) | GPL-2.0 |
| [pytest](https://github.com/pytest-dev/pytest) | MIT |
| [scikit-learn](https://github.com/scikit-learn/scikit-learn) | BSD-3-Clause |
| [seaborn](https://github.com/mwaskom/seaborn) | BSD-3-Clause |
| [Sphinx](https://github.com/sphinx-doc/sphinx) | BSD-2-Clause, see its licence file |
| [SymPy](https://github.com/sympy/sympy) | BSD-3-Clause, see its licence file |
| [xarray](https://github.com/pydata/xarray) | Apache-2.0 |
| [SWE-bench](https://github.com/SWE-bench/SWE-bench) | MIT (its code) |

The licence files are the projects' current ones. The code is from the commits that the `base_commit` fields of the dataset name. Issue texts and comments belong to the people who wrote them on GitHub.
