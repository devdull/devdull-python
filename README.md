<img src="images/dullcheck-app-mark-large.png" adeflt="/dev/dull icon" width="80">

# /dev/dull

[![Build](https://github.com/dullcheck/wuff-dev/actions/workflows/ci.yml/badge.svg)](https://github.com/dullcheck/wuff-dev/actions/workflows/ci.yml)

Code checks should be routine, predictable and easy to act on.
**Shift Left. Keep It Dull.** means catching problems early, before they become
expensive surprises. Our tools provide an audit of the files analysed, including
passing files, so you can verify what was checked.

This repository is a uv workspace containing these sibling Python packages:

| Package | Purpose |
| --- | --- |
| [Controller](packages/dull/README.md) | Discover installed wrappers and optionally run them together with `dull` |
| [Wruff](packages/wruff/README.md) | Read-only Ruff wrapper with per-file terminal and JUnit results |
| [Wjson](packages/wjson/README.md) | JSON validity checks with configurable duplicate-key warnings or failures |
| [Wcheckov](packages/wcheckov/README.md) | Read-only Checkov security checks for Terraform source |
| [Wterraform](packages/wterraform/README.md) | Read-only Terraform formatting and TFLint checks with per-file JUnit results |
| [Wyamllint](packages/wyamllint/README.md) | Read-only yamllint wrapper with per-file JUnit results |
| [Wpylint](packages/wpylint/README.md) | Read-only Pylint checks with per-file terminal and JUnit results |
| [Wmypy](packages/wmypy/README.md) | Read-only mypy checks with per-file terminal and JUnit results |
| [Wbandit](packages/wbandit/README.md) | Read-only Bandit wrapper with per-file JUnit results |
| [Wpymarkdown](packages/wpymarkdown/README.md) | Read-only PyMarkdown wrapper with per-file JUnit results |
| [Wcodespell](packages/wcodespell/README.md) | Read-only codespell wrapper with per-file JUnit results |
| [Wpysentry](packages/wpysentry/README.md) | PySentry dependency audits with per-project JUnit results |
| [`dev.dull.pytest`](packages/pytest/README.md) | Shared per-file JUnit reporting implementation |
| [`dev.dull.common`](packages/common/README.md) | Shared identity, diagnostic constants and reporting contracts |

All wrappers use the shared reporting package and depend on the common
package. Each app has its own `pyproject.toml`, source directory and package
README. The controller is optional; wrappers do not depend on it.

Wrapper names use `w` followed by the backend name. For example, Ruff runs
as `wruff`, is packaged as `dev.dull.wruff`, and defaults to `TEST-wruff.xml`.

## Namespace packages

All distributions participate in the implicit `dev.dull` Python namespace.
Each workspace project owns one subtree beneath `src/dev/dull/`:

```text
packages/
  common/src/dev/dull/common/
  pytest/src/dev/dull/pytest/
  dull/src/dev/dull/orchestrator/
  wruff/src/dev/dull/wruff/
  wjson/src/dev/dull/wjson/
  ...
```

Do not add `__init__.py` files to the `src/dev` or `src/dev/dull` directories.
The parent directories are implicit namespace packages, allowing independently
published distributions to merge into one `dev.dull` import namespace when
installed. Each concrete child package, such as `src/dev/dull/wruff`, remains a
regular Python package and contains its own `__init__.py`.

Each package's `pyproject.toml` must use namespace-aware package discovery and
include only its owned subtree. For example:

```toml
[project]
name = "dev.dull.wjson"

[tool.setuptools.packages.find]
where = ["src"]
include = ["dev.dull.wjson*"]
namespaces = true
```

Imports and distribution names use dotted names:

```python
from dev.dull.wjson import __version__
from dev.dull.common import Tool
```

Python installation metadata is intentionally not arranged in that namespace.
Package installers normalize `.` and `-` in distribution names, so
`dev.dull.wjson` appears as `dev_dull_wjson-0.1.0.dist-info/` beside the other
`dev_dull_*.dist-info/` directories. In an editable uv environment, `.pth` files
and editable finders expose the source directories; a regular wheel installation
merges each distribution's modules below `site-packages/dev/dull/`.

Custom checkers should follow the same distribution and import layout; see
[Add a custom checker](CUSTOM_CHECKER.md).

## Workspace setup

Requires Python 3.11–3.14. From the repository root, choose either
installation method below. Both install the suite and its dependencies from the
packages' `pyproject.toml` files.

### With uv

uv creates the virtual environment and installs all workspace packages:

```sh
uv sync --all-packages --no-dev
uv run --no-dev dull list
```

### With Python and pip

Create a virtual environment:

```sh
python -m venv .venv
```

Activate it with `source .venv/bin/activate` on macOS/Linux, or
`.\.venv\Scripts\Activate.ps1` in Windows PowerShell. Then install the packages
and check the available tools:

```sh
python -m pip install ./packages/common ./packages/pytest ./packages/dull ./packages/wruff ./packages/wjson ./packages/wterraform ./packages/wcheckov ./packages/wyamllint ./packages/wbandit ./packages/wpylint ./packages/wmypy ./packages/wpymarkdown ./packages/wcodespell ./packages/wpysentry
dull list
```

With either method, activate `.venv` as above, then run `dull run` from the
directory you want to check, or select tools with `dull run wruff wjson`.

Wrappers for external Python linters install them as package dependencies.
[Wjson](packages/wjson/README.md) uses Python's standard-library JSON parser.
[Wterraform](packages/wterraform/README.md) uses separately installed Terraform
and TFLint executables. [Wcheckov](packages/wcheckov/README.md) requires the
separately installed Checkov executable. For
usage and minimum tool versions, see the [Wruff](packages/wruff/README.md),
[Wyamllint](packages/wyamllint/README.md), [Wbandit](packages/wbandit/README.md),
[Wpymarkdown](packages/wpymarkdown/README.md), and
[Wcodespell](packages/wcodespell/README.md), and
[Wpysentry](packages/wpysentry/README.md) package guides.

## Run the complete suite in Docker

The [container guide](containers/README.md) covers images for Python 3.11–3.14,
read-only project mounts and JUnit reports written to a local output directory.
The image includes all wrappers and their backends, including Terraform, TFLint and Checkov.

## Develop

Follow the [custom checker guide](CUSTOM_CHECKER.md) to add a checker to `dull`.

Use the [default analysis tool validation template](ANALYSIS_TOOL_VALIDATION.md)
to check per-file output, JUnit reports and process exit codes for each wrapper.
Recursive Python scans allow `.github` by default. Use `--platform` on
`dull run`, `wruff`, `wbandit`, `wpylint`, or `wmypy` to select another platform.
The options are `github`, `azure-devops`, `gitlab`, and `circleci`.
For example, `dull run --platform azure-devops wruff wbandit wpylint`
includes `.azure-pipelines` and `.azuredevops`.
Scripts can set `DULL_PLATFORM` for subprocesses. An explicit `--platform`
takes precedence.
Common owns the shared `Platform` enum and its folder lookup. The controller
resolves the folder list once and passes it to the selected Python scanners.
Standalone wrappers resolve the same settings through common.

Add platform-independent folder names in the working directory's
`pyproject.toml`:

```toml
[tool.dull.discovery]
include-folders = [".platform-config"]
```

These entries allow traversal of the named dot-prefixed directories. The
wrappers still skip hidden files within them and honor backend exclusions.

To run installed tools together with their defaults, use `uv run dull run`.
Choose tools with `uv run dull run wruff wyamllint` or limit concurrency with
`uv run dull run --jobs 1`; see the
[controller guide](packages/dull/README.md) for registration and availability.

The `[tool.bandit]` table in the root `pyproject.toml` excludes Wruff's
intentionally invalid Python fixture from Wbandit scans. Other Python syntax
errors remain scan errors.

Install development dependencies with `uv sync --all-packages --all-groups`,
then run workspace checks from the repository root:

```sh
uv run python -m pytest
uv run wmypy
uv run wpylint packages/wjson/src/dev/dull/wjson packages/wterraform/src/dev/dull/wterraform packages/wcheckov/src/dev/dull/wcheckov packages/dull/src/dev/dull/orchestrator packages/wruff/src/dev/dull/wruff packages/common/src/dev/dull/common packages/pytest/src/dev/dull/pytest packages/wyamllint/src/dev/dull/wyamllint packages/wbandit/src/dev/dull/wbandit packages/wpylint/src/dev/dull/wpylint packages/wmypy/src/dev/dull/wmypy packages/wpymarkdown/src/dev/dull/wpymarkdown packages/wcodespell/src/dev/dull/wcodespell packages/wpysentry/src/dev/dull/wpysentry
uv run python -m ruff check packages/wjson/src/dev/dull packages/wjson/tests/unit packages/wjson/tests/integration packages/wterraform/src/dev/dull packages/wterraform/tests/unit packages/wterraform/tests/integration packages/wcheckov/src/dev/dull packages/wcheckov/tests packages/dull/src/dev/dull packages/dull/tests packages/wruff/src/dev/dull packages/common/src/dev/dull packages/pytest/src/dev/dull packages/wyamllint/src/dev/dull packages/wbandit/src/dev/dull packages/wpymarkdown/src/dev/dull packages/wcodespell/src/dev/dull packages/wpysentry/src/dev/dull packages/pytest/tests packages/wyamllint/tests/integration packages/wbandit/tests/integration packages/wpylint/src/dev/dull packages/wpylint/tests packages/wmypy/src/dev/dull packages/wmypy/tests packages/wruff/tests/unit packages/wruff/tests/integration packages/wpymarkdown/tests/integration packages/wcodespell/tests/unit packages/wcodespell/tests/integration packages/wpysentry/tests/unit
```

Tests are marked `unit` or `integration`; select either with
`uv run python -m pytest -m unit` or `uv run python -m pytest -m integration`.
Package-specific tests and examples are described in each package's README.

## CI and builds

The [GitHub Actions workflow](.github/workflows/ci.yml) runs mypy, Pylint,
Ruff, unit tests, integration tests and Wruff across Python
3.11–3.14 on Linux, Windows and macOS by default. Reports are retained as
artifacts; all checks must pass before building distributions for all packages.

Build metadata comes from [Wruff's pyproject.toml](packages/wruff/pyproject.toml).
Distribution artifacts have a `-py3.xx` suffix for each build Python version;
the `any` artifact contains unsuffixed distributions built with the highest
supported Python version.

For manual runs, set `create_release` to `true` to create or update the GitHub
Release tagged `v<project.version>`, upload the distributions and create
`v<project.version>-py3.xx` tags. Normal pushes and pull requests run validation
and builds without creating a release. The same release option publishes
Python-versioned images to GHCR and attaches Docker archives alongside the wheels;
see the [container guide](containers/README.md) for image names and tags.

[MIT License](LICENSE) · Copyright 2026 Martin Palmer.
Modification and redistribution are permitted with the copyright and license notice retained.
