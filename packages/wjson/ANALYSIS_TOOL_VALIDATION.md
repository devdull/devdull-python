# Default analysis tool validation template

Use Wruff as the reference when validating a tool. Run the installed wrapper
directly in `.venv` and compare it with the backend using the same inputs,
configuration and exclusions. For project-level tools such as Wpysentry, use
one project audit as the reporting unit.

**Every scanned file is reported.** The terminal prints exactly one status row
per scanned file, and the JUnit report records one testcase for each, including
every passing file. The short failure summary gives extra detail for failed
files. After an interrupted scan, discovered files without a completed result
also appear as `SKIPPED`.

<!-- pyml disable line-length -->
| Scenario | Expected output | Process exit code |
| --- | --- | --- |
| Clean scan | Every analysed file is `PASSED`. Warnings may appear alongside passing results. | `0` |
| Mixed scan | List passing and failing files. Include every finding for each failed file. | `1` |
| Tooling or configuration error | Show an `ERRORS` section and a separate JUnit error testcase. Mark discovered files without results `SKIPPED`. | `2` |
<!-- pyml enable line-length -->

For each run, verify the following.

1. Compare the terminal results and JUnit file cases against the backend's
   inventory. Check for exactly one result per file, including clean files,
   and verify that excluded inputs are absent. The JUnit tooling-error case
   is separate from the file inventory.
1. Check the output order against the sample below. Wruff opens with the
   environment, configuration, inputs and report destination. It then prints
   the discovered paths, backend commands and file count, followed by sorted
   `<path> <status> [<progress>%]` rows. A findings run includes source excerpts
   and a short summary grouped by failed file, then the generated report path,
   aggregate totals and fix guidance when available. Verify that the file
   counts and outcomes agree with the JUnit report. Several diagnostics can
   belong to one failed file.
1. In the findings run, use a file with multiple diagnostics to confirm that
   they stay together in one JUnit failure. Match rule codes, messages and
   source locations where the backend supplies them.
1. Capture the wrapper's exit code directly from the process. Compare it with
   the table even when a report was written. Compare inputs before and after
   the run to verify that the wrapper operates read-only.

From the workspace root on macOS or Linux, reproduce the reference runs with
the commands below. The full workspace scan includes intentionally failing
fixtures. Substitute the candidate tool and its own clean, mixed and error
inputs to validate another wrapper.

<!-- pyml disable line-length -->
```sh
(
    . .venv/bin/activate
    reports=$(mktemp -d) || exit 2
    run_wruff() {
        report=$1
        shift
        wruff_status=0
        wruff -o "$reports/$report.xml" "$@" >"$reports/$report.log" 2>&1 || wruff_status=$?
        printf '%s exit %s (%s/%s.log)\n' "$report" "$wruff_status" "$reports" "$report"
    }
    run_wruff source packages/*/src                                # 0
    run_wruff workspace .                                         # 1
    run_wruff mixed packages/wruff/tests/failures                    # 1
    run_wruff partial --fix packages/wruff/tests/failures/passing.py # 2 with a skip
    run_wruff error --wruff-invalid-option                          # 2 before discovery
)
```
<!-- pyml enable line-length -->

The `partial` run exercises Wruff's rejection of `--fix` after file discovery.

## How to read the output

<!-- pyml disable line-length -->
| Feature | What the output tells you |
| --- | --- |
| Tooling and scope | The session header identifies the platform, Python interpreter and version, Wruff and Ruff versions, workspace root, configuration mode, requested paths, read-only mode and JUnit destination. The discovered paths show where Ruff found files to check. |
| Backend commands | Each `ruff [...]` line shows the executable, arguments and elapsed time for that phase. `show files` builds the file inventory, `json` collects structured diagnostics, and `full` renders source excerpts when findings exist. |
| Progress | `collected N files` gives the size of the discovered inventory. Each sorted file row shows its status and percentage through the listing. These percentages describe the result listing after the scan. The final row reaches `100%` when the listing contains files. |
| Success and failure | `PASSED` means the file completed validation with no failing findings. `FAILED` means it has one or more diagnostics. `SKIPPED` marks a discovered file without a completed result after a tooling error. The run exits `0` for a clean scan, `1` for findings or `2` for a tooling or configuration error. |
| Diagnosis | The `FAILURES` section shows the rule, file, line and column, with source excerpts when available. The short summary groups diagnostics by failed file. The final totals show how many files failed and how many diagnostics they produced. |
| Potential solutions | Read the diagnostic's `help:` line for a suggested edit. For example, `F401` suggests removing an unused import. Ruff's `[*]` marker identifies diagnostics with an available fix, and the closing guidance distinguishes what `ruff check --fix` can apply from additional fixes that require `--unsafe-fixes`. Review the suggested changes before applying them. Wruff runs read-only. |
<!-- pyml enable line-length -->

## Expected output sample

This excerpt comes from the repository-root `wruff .` run, which printed all
127 file status rows. The sample uses `<repo>` for the workspace, `<reports>`
for the report directory and `...` where the excerpt is abbreviated. Paths,
versions and timings depend on the environment.

<!-- pyml disable line-length -->
```text
$ wruff . -o <reports>/TEST-wruff.xml
============================= Wruff session starts =============================
platform darwin -- Python 3.14.6, wruff-0.1.0, ruff 0.15.1 -- <repo>/.venv/bin/python
rootdir: <repo>
configfile: automatic per-file discovery by Ruff
testpaths: resolved by Ruff from arguments
ruff args: .
mode: read-only
report: JUnit XML -- <reports>/TEST-wruff.xml
discovered testpaths: <repo>, ...
ruff [show files] (0.0 s): <repo>/.venv/bin/ruff check . --no-fix --no-fix-only --show-files
ruff [json] (0.0 s): <repo>/.venv/bin/ruff check . --no-fix --no-fix-only --output-format json
ruff [full] (0.0 s): <repo>/.venv/bin/ruff check . --no-fix --no-fix-only --output-format full
collected 127 files

<repo>/packages/common/pyproject.toml PASSED [  0%]
...
<repo>/packages/wruff/tests/failures/long_line.py PASSED [ 74%]
<repo>/packages/wruff/tests/failures/multiple_violations.py FAILED [ 75%]
...
<repo>/pyproject.toml PASSED [100%]

=================================== FAILURES ===================================
Ruff diagnostics (fix suggestions apply to ruff check; Wruff is read-only):
E722 Do not use bare `except`
 --> packages/wruff/tests/failures/bare_except.py:5:1
  |
3 | try:
4 |     int("not a number")
5 | except:
  | ^^^^^^
6 |     pass
  |
...
Found 15 errors.
[*] 4 fixable with the `ruff check --fix` option (2 hidden fixes can be enabled with the `ruff check --fix --unsafe-fixes` option).

======================== short test summary info [ruff] ========================
...
FAILED <repo>/packages/wruff/tests/failures/multiple_violations.py
  F401: `os` imported but unused (3:8)
  F401: `sys` imported but unused (4:8)
  F841: Local variable `unused_result` is assigned to but never used (8:5)
  F821: Undefined name `missing_value` (9:12)
...
 generated JUnit XML file: <reports>/TEST-wruff.xml
========== 11 failed, 116 passed in 0.11s (127 files, 15 diagnostics) ==========
Ruff fix guidance (run fix options with ruff check; Wruff is read-only):
[*] 4 fixable with the `ruff check --fix` option (2 hidden fixes can be enabled with the `ruff check --fix --unsafe-fixes` option).
```
<!-- pyml enable line-length -->

This run listed 127 files. The 11 failed files in this historical sample were
intentional fixtures and
produced 15 diagnostics. A matching JUnit report contains 127 file testcases,
11 failures, zero errors and zero skips. The four diagnostics for
`multiple_violations.py` belong to a single failed testcase.

Current full-root scans exclude generated build outputs, `TEST-*.xml`, and
intentional `tests/failures` fixtures. Use an explicit fixture path when
validating a tool's deliberate failure cases.

The expected process exit code is `1`, confirmed by rerunning the scan in
`.venv`. In PowerShell, check `$LASTEXITCODE` immediately after `wruff .`. In a
POSIX shell, check `$?`.

## Controller output

`devdull-python --check` uses the same session layout with tools as its reporting unit.
The session header lists the environment, project root, selected tools and
versions, concurrency, platform folders when applicable, and report location.
The `devdull-python [--check ...]` lines show the worker commands. Each wrapper prints its
own file or project rows, backend commands, diagnostics and fix guidance.

The `short test summary info [devdull]` section lists every selected tool on
one line. The percentage in brackets is progress through the tool listing.
The percentage after `Files covered` is that tool's share of the project
inventory. Tools bypassed by `--fail-fast` appear as `SKIPPED`. The final
line shows the tool totals, elapsed time and controller exit code. Any tool
with a `FAILED` result makes the controller exit `1`, even if another tool
reports an error.

`devdull-python --pre-commit` uses the same worker and report pipeline but prints one
checker-first row. Each completed row includes elapsed time, coverage from the
fresh report, and passed/failed/skipped/error/warning/diagnostic counts. The
final line aggregates those report counts across all selected wrappers. Verify
the aggregate by reading each temporary `TEST-*.xml`; do not infer it from the
terminal file rows.

`devdull-python --pre-commit` selects `HEAD` paths and supported suffixes. PySentry is the
exception to file-level filtering: it selects affected projects and preserves
workspace lock scoping. If all members of one uv workspace are selected, it
collapses to one root workspace scan, matching normal `devdull-python --check` work.

## How each wrapper identifies files

Diagnostic output alone cannot establish a file inventory. A clean file can
produce no diagnostic. Use the inventory source below when validating that
every scanned file appears in the terminal and JUnit.

<!-- pyml disable line-length -->
| Wrapper | Inventory source | What needs checking |
| --- | --- | --- |
| `wruff` | Ruff's `--show-files` output | Compare against discovery with the same paths, options and exclusions. Ruff can include supported configuration files as well as Python source. |
| `wpylint` | Pylint's module reporter callbacks | Use the files Pylint actually visits. Import inference can open dependencies that are outside the audit. |
| `wmypy` | mypy source discovery and file-completion callbacks | Compare the configured sources and project imports that mypy checks. Type errors carry native codes, and files awaiting checks after a build error appear as skipped. |
| `wbandit` | Bandit's per-file JSON metrics and error records | A failed read or parse can appear in `errors` without a completed metrics record. Keep that file visible as skipped. |
| `wyamllint` | yamllint's `--list-files` output filtered to project sources | Use the same config for discovery and linting. Warnings remain visible without failing the file. |
| `wtomllint` | The TOML paths passed to tomllint | Compare the selected TOML file inventory with the terminal and JUnit cases. Check syntax diagnostics and any locations supplied by tomllint. |
| `wpymarkdown` | PyMarkdown's `list_path` API filtered to project sources | The wrapper passes each selected file to the in-process `scan_path` operation. |
| `wcodespell` | Observed text opens in a native Codespell run | Codespell 2.4 has no public list command. The observer depends on private scanner hooks. A scan interrupted during traversal reports the files reached so far and preserves results for completed files. |
| `wjson` | Files selected by Wjson and passed to Python's JSON parser | The wrapper defines discovery. Compare the inventory with the selected `.json` paths and the configured directory exclusions. |
| `wcheckov` | Explicit `.tf` file list passed to Checkov | The wrapper identifies inputs. A file with no policy results can still have been selected, for example a file containing only locals. Checkov's findings list is not a file inventory. |
| `wterraform` | Wrapper discovery of Terraform source, variables and module context | Each row represents the result of the applicable checks for that file. TFLint checks modules, and formatting checks apply to supported source formats. |
| `wpysentry` | The project passed to PySentry | The reporting unit is a project. A per-file inventory would require a backend that identifies which files it audited. |
<!-- pyml enable line-length -->

The detailed output can use the same layout across these wrappers. Show native
source locations and remediation when supplied. For line-only reports such as
Codespell, highlight a word only when its position can be identified in the
source. Keep the original line-level finding when the position is ambiguous.
