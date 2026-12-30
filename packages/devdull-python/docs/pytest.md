<!-- pyml disable-next-line MD033,MD041 -->
<img src="images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

# /dev/dull · JUnit reporting

`devdull.pytest` provides shared per-file JUnit reporting for the
[/dev/dull workspace](../../../README.md).
It creates an audit of every discovered file, including passing files, and
preserves all diagnostics for a failed file in one JUnit failure.

This package writes JUnit XML directly; it does not invoke the pytest test runner.

## Reporting contract

`ScanResult` describes the scanner data required by the renderer:

- `files`: discovered file paths.
- `diagnostics`: diagnostic dictionaries using the
  [common field names](../../common/README.md).

`FileScanResult` also provides an optional `warnings` list. Warnings appear in
the terminal's warnings summary and the testcase's JUnit `system-out`, without
making that testcase fail. Scanners without warnings remain compatible.

<!-- pyml disable line-length -->
| Outcome | CLI | JUnit |
| --- | --- | --- |
| Validated successfully | `PASSED` | Testcase without failure, error or skip |
| Validation findings | `FAILED` and `FAILURES` section | One `failure` containing every diagnostic for that file |
| Warning or disabled check on a valid file | `PASSED` and warnings summary | Details in that testcase's `system-out` |
| File not fully checked | `SKIPPED` | `skipped` with the reason |
| Tooling failure | `ERRORS` section; exit 2 | Separate tooling testcase with `error` |
<!-- pyml enable line-length -->

A skipped individual check is recorded as a warning with its reason, rather
than marking the entire file skipped when other validation did complete.

Short failure summaries name the backend, for example
`short test summary info [ruff]` or
`short test summary info [terraform + tflint]`.

A concrete tool subclasses `PytestJUnitReport`, supplies its command and scanner
identity, and implements `activity_labels()` with `PytestActivityLabels`.
[Wruff's implementation](../../wruff/src/devdull/wruff/reporting.py) is an example.
The shared methods are:

- `write_report(output, result, error=None)`: write per-file JUnit results.
- `group_diagnostics(diagnostics)`: group diagnostics by resolved filename.
- `format_diagnostic(diagnostic)`: format a code, message and source location.

For terminal sessions, call `print_pytest_start(reporter, version, paths,
config, output)` before invoking the scanner. It flushes the session banner and
the requested inputs immediately. After scanning, call
`print_pytest_collection(result)` and `print_pytest_summary(...)` to display
the observed count and each file's outcome. Dependency audits may use
`unit="projects"` for collection and summary instead of file results.

On incomplete scans, files without diagnostics are skipped and a separate
error testcase records the tooling failure. XML text is sanitised while raw
diagnostics are retained as JSON in each failure.

Use the [default analysis tool validation template](../../../ANALYSIS_TOOL_VALIDATION.md)
to verify the reporting contract against an installed wrapper.

## Develop

Requires Python 3.11–3.14 and `devdull.common`. After
[workspace setup](../../../README.md#workspace-setup), run from the repository root:

```sh
uv run python -m pytest packages/devdull-pytest/tests
```

[MIT License](../../../LICENSE)

## Change Log

### 1.0.0-rc.2

- Updated package identities, native Git hooks, and release automation.
- Refreshed backend compatibility and release verification.

### 1.0.0-rc.1

- Initial release candidate
