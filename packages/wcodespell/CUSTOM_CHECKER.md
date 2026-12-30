# Add a custom checker to /dev/dull

A custom checker is a Python package that registers a `Tool` in the
`devdull.tools` entry-point group. Install it in the same Python environment
as `devdull`. It then appears in `devdull-python --list` and can run independently or as
part of `devdull-python --check`.

The complete, independently installable example is in
[`examples/custom-checker/wlineend`](../../examples/custom-checker/wlineend). It builds
`wlineend`, a read-only check for a final newline in nonempty UTF-8 `.txt` files
in the working directory. It uses Python's standard library as the backend.

## 1. Start with the sample package

Copy the sample to a directory of your choice, or edit it in place while
exploring the project:

```text
wlineend/
  pyproject.toml
  README.md
  src/
    devdull/
      wlineend/
        __init__.py
        __main__.py
        cli.py
        plugin.py
        reporting.py
        runner.py
  tests/
    test_wlineend.py
```

Leave `devdull/` without `__init__.py`; it is an implicit namespace package.
The concrete `devdull/wlineend` package contains its own `__init__.py` and
loads the installed distribution version there.

The sample's
[`pyproject.toml`](../../examples/custom-checker/wlineend/pyproject.toml) shows the
independently published distribution name, `devdull.wlineend`, console script,
entry-point group, dependencies, and namespace-aware setuptools discovery.

The [`plugin.py`](../../examples/custom-checker/wlineend/src/devdull/wlineend/plugin.py)
descriptor is side-effect free. The registration name and `Tool.name` match
and must remain unique among installed checkers. Set `supports_pre_commit=True`
and `pre_commit_suffixes=(...)` in the descriptor after adding the wrapper's
`--pre-commit` argument. The descriptor is the single source of truth for the
file types owned by the checker, so `devdull-python --pre-commit` and the standalone
wrapper apply the same selection policy.

Set `pre_commit_excludes=(...)` for package-specific paths. Add
`supports_line_length=True` only when the backend accepts the controller's
shared `--line-length` fallback; project configuration must override it.

The controller calls `main([])` by default. With `--output-dir`, it passes
`["-o", "<absolute report path>"]`. Set `report_option` on the descriptor
if your command uses a different flag. Give each checker its own report
filename so several checkers can write to the same directory.

## 2. Split scanning, reporting, and command handling

The sample follows the same module boundaries as the production wrappers:

- [`runner.py`](../../examples/custom-checker/wlineend/src/devdull/wlineend/runner.py)
  owns file discovery, backend work, diagnostics, and completion tracking.
- [`reporting.py`](../../examples/custom-checker/wlineend/src/devdull/wlineend/reporting.py)
  supplies tool-specific terminal and JUnit labels.
- [`cli.py`](../../examples/custom-checker/wlineend/src/devdull/wlineend/cli.py)
  owns argument parsing, the reporting lifecycle, and exit codes.
- [`__main__.py`](../../examples/custom-checker/wlineend/src/devdull/wlineend/__main__.py)
  supports `python -m devdull.wlineend`.

Use `add_precommit_argument()` and `resolve_tool_paths()` from
`devdull.common.precommit` to implement the wrapper option. Supply suffixes for
the file types that wrapper owns in its `Tool` descriptor, rather than repeating
them in the CLI. Unrelated files from the latest commit are then ignored
without producing configuration or unsupported-file errors.

`devdull-python --pre-commit` writes temporary reports outside the project and reads each
report for completed, failed, skipped, error, warning and diagnostic counts.
Keep warning records in `result.warnings`; the shared reporter writes them into
JUnit `system-out` for the aggregate.

Record files before checking them, including files with no findings. Add a
file to `completed_files` only after the check finishes. If a scan stops
partway through, the reporter marks pending files `SKIPPED` and adds a
separate JUnit error case. Preserve the backend's rule codes and source
locations in `diagnostics` and place non-failing messages in `warnings`.

Each standalone checker returns `0` for a clean scan, `1` for findings, or
`2` for a tooling or configuration error. Use the
[analysis tool validation template](ANALYSIS_TOOL_VALIDATION.md) to verify file
coverage, progress, error handling, and exit codes.

## 3. Install and verify

From the /dev/dull repository root, with the target virtual environment active:

```sh
uv sync --all-packages --all-groups
uv pip install --editable examples/custom-checker/wlineend
uv run python -m pytest examples/custom-checker/wlineend/tests
```

Run the following from an empty test directory. The sample has one passing file
and one finding. Both scan commands should exit `1`.

```sh
printf 'ready\n' > good.txt
printf 'missing newline' > bad.txt
devdull-python --list
devdull-python --version
wlineend --version
wlineend
devdull-python --check wlineend --output-dir ./reports
```

Confirm that both files appear in the terminal and
`reports/TEST-wlineend.xml`. Add the missing newline and rerun for exit `0`.
Then add a `.txt` file containing invalid UTF-8 and rerun for exit `2`.

Run `devdull-python --pre-commit` after committing a dependency manifest or `.txt` source
to exercise the controller selection path. Normal `devdull-python --check` scans the
wrapper's full configured defaults. Use `--pre-commit` to scan changed `HEAD` paths.

## Connecting a different backend

- For a Python dependency, list it in `[project].dependencies` and
  `required_distributions`. For a separately installed command, use
  `required_executables` so `devdull-python --list` can flag a missing backend on `PATH`.
  The [Wterraform descriptor](../wterraform/src/devdull/wterraform/plugin.py)
  declares two executables.
- For subprocess backends, use `CommandScanResult.run()` to capture the actual
  command and timing. Map the backend status to the wrapper's exit codes and
  use its discovery output or callbacks to identify clean files as well as
  failures.
- Report executable versions from the same `PATH` used for scanning. Use
  `print_package_version()` for Python package versions and
  `executable_version()` with `print_version()` for commands that support
  `--version`.
- `devdull-python --outdated` uses installed dependency metadata for Python packages. To
  enable release checks for an external tool, declare a `BackendSource` in
  `backend_sources`. Its name must match the key in your `--version` JSON.
  See the [controller guide](../devdull-python/README.md) for source overrides and
  constraints.
