<img src="images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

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
| [Wuff](packages/wuff/README.md) | Read-only Ruff wrapper with per-file terminal and JUnit results |
| [Wson](packages/wson/README.md) | JSON validity checks with configurable duplicate-key warnings or failures |
| [Wterra](packages/wterra/README.md) | Read-only Terraform formatting and TFLint checks with per-file JUnit results |
| [Wamllnt](packages/wamllnt/README.md) | Read-only yamllint wrapper with per-file JUnit results |
| [Wandit](packages/wandit/README.md) | Read-only Bandit wrapper with per-file JUnit results |
| [Wymarkdownlnt](packages/wymarkdownlnt/README.md) | Read-only PyMarkdown wrapper with per-file JUnit results |
| [Wcodespell](packages/wcodespell/README.md) | Read-only codespell wrapper with per-file JUnit results |
| [Wysentry](packages/wysentry/README.md) | PySentry dependency audits with per-project JUnit results |
| [`dev.dull.pytest`](packages/pytest/README.md) | Shared per-file JUnit reporting implementation |
| [`dev.dull.common`](packages/common/README.md) | Shared identity, diagnostic constants and reporting contracts |

All wrappers use the shared reporting package and depend on the common
package. Each app has its own `pyproject.toml`, source directory and package
README. The controller is optional; wrappers do not depend on it.

## Workspace setup

Requires Python 3.11–3.14 and uv. From the repository root:

```sh
uv sync --all-packages --all-groups
uv run dull list
uv run wuff --version
uv run wamllnt --version
uv run wandit --version
uv run wymarkdownlnt --version
uv run wcodespell --version
uv run wysentry --version
```

Wrappers for external Python linters install them as package dependencies.
[Wson](packages/wson/README.md) uses Python's standard-library JSON parser.
[Wterra](packages/wterra/README.md) uses separately installed Terraform
and TFLint executables. For
usage and minimum tool versions, see the [Wuff](packages/wuff/README.md),
[Wamllnt](packages/wamllnt/README.md), [Wandit](packages/wandit/README.md),
[Wymarkdownlnt](packages/wymarkdownlnt/README.md), and
[Wcodespell](packages/wcodespell/README.md), and
[Wysentry](packages/wysentry/README.md) package guides.

## Run the complete suite in Docker

The [container guide](containers/README.md) covers images for Python 3.11–3.14,
read-only project mounts and JUnit reports written to a local output directory.
The image includes all wrappers and their backends, including Terraform and TFLint.

## Develop

To run installed tools together with their defaults, use `uv run dull run`.
Choose tools with `uv run dull run wuff wamllnt` or limit concurrency with
`uv run dull run --jobs 1`; see the
[controller guide](packages/dull/README.md) for registration and availability.

The repository's `.bandit` excludes Wuff's intentionally invalid Python
fixture from root Wandit scans. Other Python syntax errors remain scan errors.

Run workspace checks from the repository root:

```sh
uv run python -m pytest
uv run python -m mypy
uv run python -m pylint packages/wson/src/dev/dull/wson packages/wterra/src/dev/dull/wterra packages/dull/src/dev/dull/orchestrator packages/wuff/src/dev/dull/wuff packages/common/src/dev/dull/common packages/pytest/src/dev/dull/pytest packages/wamllnt/src/dev/dull/wamllnt packages/wandit/src/dev/dull/wandit packages/wymarkdownlnt/src/dev/dull/wymarkdownlnt packages/wcodespell/src/dev/dull/wcodespell packages/wysentry/src/dev/dull/wysentry
uv run python -m ruff check packages/wson/src/dev/dull packages/wson/tests/unit packages/wson/tests/integration packages/wterra/src/dev/dull packages/wterra/tests/unit packages/wterra/tests/integration packages/dull/src/dev/dull packages/dull/tests packages/wuff/src/dev/dull packages/common/src/dev/dull packages/pytest/src/dev/dull packages/wamllnt/src/dev/dull packages/wandit/src/dev/dull packages/wymarkdownlnt/src/dev/dull packages/wcodespell/src/dev/dull packages/wysentry/src/dev/dull packages/pytest/tests packages/wamllnt/tests/integration packages/wandit/tests/integration packages/wuff/tests/unit packages/wuff/tests/integration packages/wymarkdownlnt/tests/integration packages/wcodespell/tests/unit packages/wcodespell/tests/integration packages/wysentry/tests/unit
```

Tests are marked `unit` or `integration`; select either with
`uv run python -m pytest -m unit` or `uv run python -m pytest -m integration`.
Package-specific tests and examples are described in each package's README.

## CI and builds

The [GitHub Actions workflow](.github/workflows/ci.yml) runs mypy, Pylint,
Ruff, unit tests, integration tests and Wuff across Python
3.11–3.14 on Linux, Windows and macOS by default. Reports are retained as
artifacts; all checks must pass before building distributions for all packages.

Build metadata comes from [Wuff's pyproject.toml](packages/wuff/pyproject.toml).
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
