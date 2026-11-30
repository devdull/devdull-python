<img src="../../images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

# /dev/dull · Controller

`dev.dull` provides the optional `dull` command. It discovers installed wrappers
and runs them concurrently with their defaults. Each standalone command remains
available and owns its configuration, terminal output and JUnit report.

## Install and use

Requires Python 3.11–3.14. From this repository's root:

```sh
uv sync --all-packages --all-groups
uv run dull list
uv run dull list --verbose
uv run dull list --json
uv run dull run
uv run dull run wuff wamllnt
uv run dull run --jobs 1
uv run dull run --fail-fast
uv run dull run --output-dir ../dull-reports
uv run dull run --summary-markdown ../dull-reports/summary.md
```

Installing the controller alone does not install any wrappers. Install the
wrappers you want into the same Python environment. `dull list` shows a compact
table of tool names, versions, readiness and descriptions, followed by any
missing-dependency reasons. Add `--verbose` (or `-v`) for package locations,
the Python interpreter and executable paths. Use `dull list --json` for structured
output containing all capability details and readiness counts, suitable for
scripts or PowerShell's `ConvertFrom-Json`. Listing does not run scans.

`dull run` selects all installed registrations alphabetically, or the named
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
status, original exit code and elapsed time. Exit **0** means all selected tools
passed, **1** means findings were reported, and **2** means a tool was unavailable
or an execution/registration error occurred. Errors take precedence over findings.
An empty tool set or unknown tool name also returns 2. `--fail-fast` reports how
many remaining tools were not run. No combined JUnit file is generated.

Use `--output-dir PATH` to create a directory and write each selected tool's
separate JUnit report there. Otherwise each wrapper uses its default report path.
The controller passes only the report option when this directory is supplied;
scan paths and lint settings keep their defaults. Registered report filenames
must be unique. See the [container guide](../../containers/README.md) for a
prebuilt suite with read-only project and writable report mounts.

Use `--summary-markdown PATH.md` to export the controller's summary, including
tool statuses, exit codes, elapsed times, and tools not started by `--fail-fast`.
The file is replaced on subsequent runs. Put it outside scanned paths if it
should not be checked by Markdown or spelling tools. A summary write failure
returns exit 2.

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
show `N/A (project audit)` rather than claiming coverage of individual files.
An empty inventory shows `0/0 [0.0%]`.

## Register another tool

Add an entry point to the provider's `pyproject.toml`:

```toml
[project.entry-points."dev.dull.tools"]
example = "example_package.plugin:tool"
```

Provide a lightweight descriptor without importing the CLI or running checks:

```python
from dev.dull.common import Tool

tool = Tool(
    name="example",
    description="Example checks",
    entry_point="example_package.cli:main",
    required_distributions=("example-linter",),
    required_executables=("example-linter",),
    report_filename="TEST-example.xml",
    report_option="-o",
)
```

The callable must accept an argument list and return an integer exit code.
The controller passes `[]` by default, or `[report_option, absolute_report_path]`
when `--output-dir` is supplied. Declare `report_filename` to support that option;
`report_option` defaults to `-o`.
Requirement fields are optional; declare what the wrapper actually uses.
Registration names must be unique and match the descriptor's name. Broken or
duplicate registrations are listed as unavailable rather than silently selected.

Discovery uses installed distribution metadata in the current Python environment,
including editable installs. Merely checking out a source directory or installing
a wrapper in another virtual environment does not register it here. No central
registry, filesystem search or additional plugin dependency is needed.

The default integration suite includes a prerequisite test per registered checker.
It fails when a declared executable is missing from `PATH` or a Python backend
cannot be imported. API-only backends such as PyMarkdown and stdlib JSON do not
require an unused CLI executable. These checks run with integration tests, leaving
unit tests independent of installed external tools.

[Workspace setup](../../README.md) · [Shared contract](../common/README.md) · [MIT License](../../LICENSE)
