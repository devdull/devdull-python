<!-- pyml disable-next-line MD033,MD041 -->
<img src="images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

# /dev/dull · Controller

`devdull` provides the optional `devdull` command. It discovers installed wrappers
and runs them concurrently with their defaults. Each standalone command remains
available and owns its configuration, terminal output and JUnit report.

## Install and use

Requires Python 3.11–3.14. From this repository's root:

```sh
uv sync --all-packages --all-groups
uv run devdull-python --version
uv run devdull-python --pre-commit
uv run devdull-python --list
uv run devdull-python --list --verbose
uv run devdull-python --list --json
uv run devdull-python --check
uv run devdull-python --check wruff wyamllint
uv run devdull-python --check --jobs 1
uv run devdull-python --check --fail-fast
uv run devdull-python --check --output-dir ../devdull-reports
uv run devdull-python --check --summary-markdown ../devdull-reports/summary.md
```

Installing the controller alone does not install any wrappers. Install the
wrappers you want into the same Python environment. `devdull-python --list` shows a compact
table of tool names, versions, readiness and descriptions, followed by any
missing-dependency reasons. Add `--verbose` (or `-v`) for package locations,
the Python interpreter and executable paths. Use `devdull-python --list --json` for structured
output containing all capability details and readiness counts, suitable for
scripts or PowerShell's `ConvertFrom-Json`. Listing does not run scans.

`devdull-python --version` emits a JSON document with the controller version and a
`tools` array. Each bundled wrapper also emits JSON from its own `--version`
command, with its version and a `backends` object. Backend versions that could
not be detected are `null`. For wrappers that return plain text, the controller
uses the installed package version. Query failures go to stderr.

`devdull-python --outdated` compares the backend versions reported by the selected
wrappers with the newest releases allowed by their constraints. For tools
launched through `PATH`, the version probe uses the same executable as the scan.

```sh
devdull-python --outdated
devdull-python --outdated wterraform wruff
devdull-python --outdated --json
```

The command reads HTTPS release metadata and leaves the environment untouched.
Python dependencies use the wrapper's installed dependency metadata and the
[PyPI Simple Index](https://docs.pypi.org/api/index-api/). The lookup for
dependencies installed in Dull's Python environment filters on interpreter and
wheel compatibility. Terraform uses the HashiCorp release index, and TFLint
uses [GitHub Releases](https://docs.github.com/en/rest/releases/releases#list-releases).
Native release checks use the current platform and architecture.
Backends without a separate release source, such as Python's standard
library, show `N/A` in the status column.

Use the working directory's `pyproject.toml` to specify an additional constraint
or an alternate source for an existing backend. The source must expose the same
metadata format as the default source.

```toml
[tool.devdull.outdated.ruff]
constraint = "==0.15.1"
source = "https://pypi.org/simple/ruff/"

[tool.devdull.outdated.tflint]
constraint = ">=0.60,<0.70"
```

Project constraints are combined with the wrapper's requirements. The command
does not use an installer's lockfile or need an installer such as uv. It returns
`0` when checks complete, including when an update is available, and `2` when
a backend version or its release metadata is unavailable.

`devdull-python --check` selects all installed registrations alphabetically, or the named
tools in the supplied order. It runs up to the number of available CPUs at
once; use `--jobs N` (or `-j N`) to set the limit, or `--jobs 1` for sequential
execution. Each runs in a child process using the controller's Python
interpreter and current directory. Wrapper session banners
are displayed as scans start; remaining tool output is grouped and displayed
when each tool finishes. Normal tool defaults and configuration
discovery apply; no shared lint policy is added. To choose paths or linter
options, use the standalone wrapper command.

The controller continues after failures and unavailable tools unless
`--fail-fast` is supplied. With `--fail-fast`, tooling errors stop new tools
from starting, while already running tools finish. Findings (exit 1) do not
stop the run. Its final summary includes each attempted tool's
status, original exit code and elapsed time. Exit **1** means at least one tool
reported findings, including runs that also had tooling errors. Exit **2** means
a tool was unavailable or an execution or registration error occurred without
any findings. Exit **0** means all selected tools passed.
An empty tool set or unknown tool name also returns 2. The terminal summary
lists each selected tool on one line and marks any tool bypassed by
`--fail-fast` as `SKIPPED`. No combined JUnit file is generated.

`devdull-python --pre-commit` is a focused, sequential mode. It selects staged dependency
and source files. It prints a deduplicated Git-style status line for every eligible file, then runs only wrappers that advertise the matching file types,
suppresses per-file diagnostic blocks, and prints one checker-first row with
elapsed time plus JUnit-derived file counts. It always continues after findings
so the aggregate contains all selected wrappers. Standalone wrapper commands
keep their detailed output.

Use `--output-dir PATH` to create a directory and write each selected tool's
separate JUnit report there. Otherwise each wrapper uses its default report path.
The controller passes only the report option when this directory is supplied;
scan paths and lint settings keep their defaults. Registered report filenames
must be unique. See the [container guide](../../../containers/README.md) for a
prebuilt suite with read-only project and writable report mounts.

Use `--summary-markdown PATH.md` to export the controller's summary, including
tool statuses, exit codes, elapsed times, and tools not started by `--fail-fast`.
The file is replaced on subsequent runs. Put it outside scanned paths if it
should not be checked by Markdown or spelling tools. A summary write failure
returns exit 2 when the tools reported no findings.

Each checker’s summary includes `Files covered: 12/40 [30.0%]`, comparing unique
completed file audits with the project inventory captured before scanning. Files
with findings count as audited; skipped files and tooling-error cases do not.
The CLI and Markdown summary use the same counts. Percentages are independent
and may overlap when several checkers audit the same files.

The inventory includes regular project files of all types. It excludes symlinks,
version-control metadata, virtual environments, dependency and tool caches,
`node_modules`, `build`, `dist`, bytecode, coverage output, generated `TEST-*.xml`
reports, the selected output directory and the requested Markdown summary.
These inventory exclusions are independent of each checker’s configured excludes;
a file ignored by a checker can still be part of the project total. Missing,
stale or unreadable JUnit reports show `N/A`. Project-level dependency audits
show the completed project count as `N projects (project audit)`. An empty
inventory shows `0/0 [0.0%]`.

The final summary aggregates passed, failed, skipped, error, warning and
diagnostic counts from all fresh JUnit reports. With `--pre-commit`, warning counts
represent individual warning records, not merely testcases containing warnings.

## Configure tool modes

Set tool modes in the working project's `pyproject.toml`.

```toml
[tool.devdull.tools]
wruff = "enable"
wcheckov = "disable"
wpysentry = "warning"
```

- `enable` runs a tool normally and is the default for omitted tools.
- `disable` removes a tool from the controller's listings, version checks,
  update checks, and runs, including pre-commit.
- `warning` lets a tool run and keeps its original exit code in the summary.
  Tool failures and errors appear as warnings in the JUnit testcase
  `system-out` and let the remaining tools run. A warning alone does not
  make the controller exit nonzero.

Standalone wrapper commands use their normal settings and exit codes.

For finer control, put the same table in a package's own `pyproject.toml`.
Only the listed tool modes override parent settings. The controller reads
the settings from outermost to innermost and stops at the repository boundary.
Run from the package directory or select it from the workspace root:

```sh
devdull-python --check --package packages/wruff
```

The package directory becomes the working directory for the scan. Paths
passed to `--output-dir` and `--summary-markdown` are relative to where you
invoke the controller.

## Register another tool

Follow the [custom checker guide](../../../CUSTOM_CHECKER.md) to package a
checker, wire up the shared reporting, and register it with `devdull`.

Each wrapper's integration suite includes a prerequisite test based on its
installed registration. It fails when a required executable is missing from
`PATH` or a required Python distribution is missing from the active environment.
For example, Wterraform checks both `terraform` and `tflint`. API-only backends
such as PyMarkdown and stdlib JSON use their Python environment. Unit tests
remain independent of installed external tools.

[Workspace setup](../../../README.md) · [Shared contract](../../common/README.md) · [MIT License](../../../LICENSE)

## Change Log

### 1.0.0-rc.2

- Updated package identities, native Git hooks, and release automation.
- Refreshed backend compatibility and release verification.

### 1.0.0-rc.1

- Initial release candidate
