<img src="../../images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

# /dev/dull · Wuff

[![Build](https://github.com/dullcheck/wuff-dev/actions/workflows/ci.yml/badge.svg)](https://github.com/dullcheck/wuff-dev/actions/workflows/ci.yml)

**Wuff is the /dev/dull [Ruff](https://docs.astral.sh/ruff/) wrapper.** It turns Ruff's
diagnostics into **one JUnit test result per analysed file**, including passing
files. It makes lint results easy to review alongside tests in your CI pipeline.

Wuff provides an **audit of every file analysed**, recording each file's outcome
in the terminal and JUnit report. This lets you verify which files were checked,
including those with no issues, rather than relying on a green tick or a list
of failures alone. The audit reflects Ruff's discovery and your configured exclusions.

The terminal output follows pytest's style: `PASSED` / `FAILED` file results,
source excerpts, a failures section and a final summary. Wuff uses your project's
Ruff configuration and keeps scans read-only. You decide when to apply fixes.

## Install

Requires Python 3.11–3.14 and Ruff 0.2.0 or later. From the repository root:

```sh
uv sync --all-packages --all-groups
uv run wuff --version
```

The distribution is `dev.dull.wuff`; the command is `wuff`. It depends on the
sibling [common](../common/README.md) and [reporting](../pytest/README.md)
packages. Ruff is installed as a dependency and must be available on `PATH`.

## Use

Run from the project you want to inspect. With the workspace environment active,
use `wuff`; from this workspace root, use `uv run wuff`:

```sh
wuff                                  # Scan the current directory
wuff src tests                        # Choose paths in your project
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

- **0** — clean scan.
- **1** — lint violations.
- **2** — tooling or configuration error.

## CI

Use Wuff's exit code to fail validation and collect its JUnit report even when
lint fails. Ready-to-adapt examples:

- [GitHub Actions](../../examples/ci/github-actions.yml)
- [Azure DevOps](../../examples/ci/azure-pipelines.yml)
- [GitLab CI](../../examples/ci/gitlab-ci.yml)

For this repository's validation, build and release process, see the
[workspace README](../../README.md#ci-and-builds).

## Tests and samples

Run Wuff's tests from the repository root:

```sh
uv run python -m pytest packages/wuff/tests
uv run wuff packages/wuff/src/dev/dull/wuff packages/wuff/tests/unit packages/wuff/tests/integration
```

The deliberately failing [samples](tests/failures/README.md) can be inspected
with `uv run wuff packages/wuff/tests/failures`. These are excluded from normal
CI lint scans and exercised by integration tests.

[Workspace setup and development](../../README.md) · [MIT License](../../LICENSE)

## Optional orchestration

Run this wrapper with its defaults alongside other installed tools using
`dull run wuff`. See the [controller guide](../dull/README.md) for
discovery, tool selection and execution.
