<img src="images/dullcheck-logo-light-background.png" alt="DullCheck — Shift Left. Keep It Dull." width="480">

# Wuff

[![Build](https://github.com/dullcheck/wuff-dev/actions/workflows/ci.yml/badge.svg)](https://github.com/dullcheck/wuff-dev/actions/workflows/ci.yml)

**Wuff is a [Ruff](https://docs.astral.sh/ruff/) wrapper.** It turns Ruff's diagnostics into
**one JUnit test result per analysed file**, including passing files. It makes
lint results easy to review alongside tests in your CI pipeline.

Wuff provides an **audit of every file analysed**, recording each file's outcome
in the terminal and JUnit report. This lets you verify which files were checked,
including those with no issues, rather than relying on a green tick or a list
of failures alone. The audit reflects Ruff's discovery and your configured exclusions.

Code checks should be routine, predictable and easy to act on.
“Shift Left. Keep It Dull.” means catching problems early, before they become
expensive surprises. Wuff supports that approach by presenting lint results
alongside tests in a familiar format.

The terminal output follows pytest's style: `PASSED` / `FAILED` file results,
source excerpts, a failures section and a final summary. Wuff uses your project's
Ruff configuration and keeps scans read-only. You decide when to apply fixes.

## Compatibility

### Python versions

> Requires Python 3.11–3.14.

### Minimum Ruff version

    Any version of ruff >=-0.2.0

## Install

Requires Python 3.11–3.14. From a checkout of this repository:

```sh
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install .
```

Ruff is installed as a dependency and must be available on `PATH`.


## Use

```sh
wuff                                  # Scan the current directory
wuff src tests                        # Choose paths
wuff src --ignore F841                 # Pass Ruff options directly
wuff src --config ruff.toml            # Choose Ruff configuration
wuff src -o reports/TEST-ruff.xml       # Choose the JUnit destination
wuff --version                        # Show Wuff and Ruff versions
```

Paths and Ruff options pass through in their original order, so you can use
options such as `--select`, `--ignore`, `--exclude` and `--config` just as with
`ruff check`. No `--` separator is needed. Wuff handles `-o` / `--output`,
`--help` and `--version` itself; Ruff validates the remaining arguments.

The default report is `TEST-ruff.xml`. Each failed file contains all its Ruff
diagnostics. Incomplete scans report a tooling error and mark unchecked files
as skipped. Options that modify source files or conflict with Wuff's reporting
are rejected.

Exit codes:
 - **0** clean scan
 - **1** lint violations
 - **2** tooling or configuration error.

## CI

Use Wuff's exit code to fail validation and collect its JUnit report even when
lint fails. Ready-to-adapt examples:

- [GitHub Actions](examples/ci/github-actions.yml)
- [Azure DevOps](examples/ci/azure-pipelines.yml)
- [GitLab CI](examples/ci/gitlab-ci.yml)

This repository's [CI workflow](.github/workflows/ci.yml) runs mypy, Pylint,
Ruff, unit tests, integration tests and Wuff as separate steps across Python
3.11–3.14 on Linux, Windows and macOS. Reports are retained as artifacts;
all checks must pass before building distributions.

Distribution builds use the package version from `pyproject.toml`. Artifacts are
published per Python version with a `-py3.xx` suffix, plus an unsuffixed `any`
artifact built from the highest supported Python version declared in
`pyproject.toml`.

For manual runs (`workflow_dispatch`), set `create_release` to `true` to create
or update a GitHub Release tagged `v<project.version>`, upload all built
distributions, and create Git tags per Python version in the form
`v<project.version>-py3.xx`.

## Develop

```sh
python -m pip install -e ".[dev]"
python -m pytest
python -m mypy
python -m pylint src/dullcheck/wuff
python -m ruff check src/dullcheck tests/unit tests/integration
```

Tests are marked `unit` or `integration`; select either with `pytest -m unit`
or `pytest -m integration`. Deliberately failing [samples](tests/failures/README.md)
can be inspected with `wuff tests/failures`.

[MIT License](LICENSE) · Copyright 2026 Martin Palmer.
Modification and redistribution are permitted with the copyright and license notice retained.
