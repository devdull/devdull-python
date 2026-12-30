# Copilot instructions

## Workspace and commands

This is a uv workspace of independently published Python distributions under
`packages/`. Use Python 3.11-3.14 and run commands from the repository root.

```sh
# Install all workspace packages and development dependencies.
uv sync --all-packages --all-groups

# Run the complete checks.
uv run python -m pytest
uv run python -m mypy
uv run python -m pylint packages/wjson/src/devdull/wjson packages/wterraform/src/devdull/wterraform packages/devdull-python/src/devdull/orchestrator packages/wruff/src/devdull/wruff packages/common/src/devdull/common packages/devdull-pytest/src/devdull/pytest packages/wyamllint/src/devdull/wyamllint packages/wbandit/src/devdull/wbandit packages/wpymarkdown/src/devdull/wpymarkdown packages/wcodespell/src/devdull/wcodespell packages/wpysentry/src/devdull/wpysentry
uv run python -m ruff check packages/wjson/src/devdull packages/wjson/tests/unit packages/wjson/tests/integration packages/wterraform/src/devdull packages/wterraform/tests/unit packages/wterraform/tests/integration packages/devdull-python/src/devdull packages/devdull-python/tests packages/wruff/src/devdull packages/common/src/devdull packages/devdull-pytest/src/devdull packages/wyamllint/src/devdull packages/wbandit/src/devdull packages/wpymarkdown/src/devdull packages/wcodespell/src/devdull packages/wpysentry/src/devdull packages/devdull-pytest/tests packages/wyamllint/tests/integration packages/wbandit/tests/integration packages/wruff/tests/unit packages/wruff/tests/integration packages/wpymarkdown/tests/integration packages/wcodespell/tests/unit packages/wcodespell/tests/integration packages/wpysentry/tests/unit
```

Tests are selected through the root `pyproject.toml`. Use markers for broad
selection and normal pytest node IDs for focused runs:

```sh
uv run python -m pytest -m unit
uv run python -m pytest -m integration
uv run python -m pytest packages/wruff/tests
uv run python -m pytest packages/wruff/tests/unit/test_runner.py::test_missing_ruff
```

External backends must be available for integration tests. In particular,
`wterraform` requires `terraform` and `tflint` on `PATH`; most other wrappers
install their Python backends through package dependencies. Unit tests mock
external executables and must remain independent of them.

Build every distribution with `uv build --all-packages`. CI also validates the
built commands, matching the root workflow's mypy, Pylint, Ruff, unit,
integration, and Wruff runs.

## Architecture

- `packages/common`: shared namespace constants, the diagnostic field contract,
  and the `Tool` registration descriptor for the controller.
- `packages/devdull-pytest`: shared terminal and direct JUnit XML reporting. It does not
  invoke pytest. Most wrappers turn each scanned file into one JUnit testcase.
- `packages/devdull-python`: optional `devdull` controller. It discovers `devdull.tools`
  entry points, checks declared requirements, and invokes selected wrappers in
  child processes; wrappers do not depend on the controller.
- Checker packages (`wruff`, `wjson`, `wterraform`, `wyamllint`, `wbandit`,
  `wpymarkdown`, `wcodespell`, `wpysentry`): own their CLI, backend discovery,
  option validation, scan execution, and tool-specific reporting labels.

A typical wrapper flows through `cli.py` -> `runner.py` -> `reporting.py`.
The CLI publishes a complete or partial result even after scan errors. Runners
discover the input inventory before linting so tooling failures can mark
unvalidated files as skipped rather than silently dropping them. Wpysentry is
the main exception to per-file reporting: it records one project audit.

The controller passes only each wrapper's report option during `devdull-python --check`; paths
and backend configuration remain owned by the standalone wrapper. It normalizes
final status to `0` for no findings, `1` for findings, and `2` for tooling or
configuration errors.

## Repository-specific conventions

- Preserve the read-only contract. Wrappers report findings and source context
  but must not apply fixes or overwrite scanned inputs. Reject backend options
  that enable mutation or bypass the wrapper's required output.
- Use the shared diagnostic keys from `devdull.common.constants`:
  `filename`, `code`, `message`, and `location` with one-based `row` and
  `column`. Keep raw backend diagnostics in failures where the existing
  reporter supports it; do not replace them with lossy summary text.
- On normal validation use the `FileScanResult` and
  `PytestJUnitReport` facilities from `devdull.pytest`. Concrete reporters
  supply command/backend identity and `PytestActivityLabels`. Warnings belong in
  `result.warnings`; validation findings belong in `result.diagnostics`;
  warnings do not make the testcase fail.
- Keep discovered files in `result.files` before external work that can fail.
  A wrapper error should produce exit `2`, a separate JUnit tooling-error case,
  and skipped cases for discovered inputs not fully checked.
- Follow the pytest-style terminal lifecycle: flush the session/start details
  before scanning, report the observed collection afterward, then print
  per-file outcomes and a final summary. This ordering is also important to the
  controller's live session banners.
- Plugin modules must stay lightweight. A `plugin.py` descriptor is loaded by
  discovery and must not import the CLI, start a scan, or perform backend work.
  Its registered name must match `Tool.name`; declare only genuinely required
  distributions and executables.
- CLI `main` functions accept an optional argument list and return an integer.
  Version, clean, findings, and tooling-error paths are explicitly tested
  rather than relying on uncaught exceptions.
- Unit tests use `pytest-subprocess` (`fp`) for exact command assertions and
  autouse fixtures to prevent accidental execution of real tools. Integration
  tests run installed entry points/backends against deliberately failing
  samples under each package's `tests/failures/`; keep those fixtures outside
  normal lint target lists.
- Root tool configuration is centralized in `pyproject.toml`. When a package is
  added or renamed, update the uv workspace/source mappings, pytest paths and
  coverage targets, mypy paths/files, Pylint/Ruff argument lists in CI and
  documentation, its own `pyproject.toml`, and controller/container smoke
  expectations as applicable.
