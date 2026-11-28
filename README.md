# Wuff

Licensed under the [MIT License](LICENSE), copyright 2026 Martin Palmer.
Modification and redistribution are permitted provided the copyright and license
notice are retained.

Wuff 0.1.0 (`dullcheck.wuff`) is a reporting adapter for an externally installed Ruff. It runs
Ruff's native file discovery and JSON checks, then produces one JUnit testcase
per discovered file, including files with no violations. All diagnostics for a
file appear together in a single failure, preserving Ruff's codes, messages,
locations and complete raw JSON objects.

Wuff provides a read-only view of the code. It never applies fixes, formats source
files or adds suppression comments. Users are responsible for making changes;
Wuff reports the results of inspecting their code. Its JUnit reports are generated
output, not changes to the source being inspected. Options that request source
modification are rejected.

Wuff is configuration-transparent. The calling project owns rule selection,
Python targets, line lengths, exclusions and per-file exceptions. Wuff contains
no Ruff configuration and introduces no lint policy. Ruff resolves the caller's
configuration using its normal rules. Wuff only controls discovery, machine-readable
output and non-destructive execution. It overrides configured automatic fixing
with `--no-fix --no-fix-only`.

The Python package lives at `src/dullcheck/wuff` under the shared `dullcheck`
namespace (PEP 420). The distribution name is `dullcheck.wuff`; the CLI command
is `wuff`.

## Install

Requires Python 3.11–3.14 and `ruff` on PATH. Ruff is deliberately absent from
Wuff's dependencies; install your organisation's chosen version separately.
Integration tests and CI currently exercise Ruff 0.15.1.

```sh
python -m venv .venv
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
ruff --version
```

Command-line parsing uses Python's standard-library `argparse`; no additional
parser dependency is required. Runtime dependency minimums and development pins
are declared in `pyproject.toml`; transitive dependencies are resolved by the installer.

## Use

```sh
wuff                                     # current directory → TEST-ruff.xml
python -m dullcheck.wuff src tests                  # module entry point
wuff src -o reports/TEST-ruff.xml         # custom report destination
wuff --version                           # Wuff and available Ruff versions
wuff src --config project-ruff.toml       # caller-owned configuration
wuff src --select F,E --exclude vendor
wuff ./tests/failures/ --ignore F841
wuff --config 'line-length=100'
```

`build/` and `dist/` are ignored by this repository and excluded from normal
Ruff discovery. To enforce their exclusion even when paths are passed explicitly,
use the caller-owned options:

```sh
wuff . --extend-exclude build,dist --force-exclude
```

Pass paths and Ruff options directly, just as with `ruff check`; no `--`
separator is required. Wuff consumes its own `-o` / `--output`, `--help` and
`--version` options and forwards the remaining arguments in their original order.
The parser does not interpret Ruff's option values as paths or accept abbreviated Wuff
options. Ruff validates its own option names and values.
The earlier `wuff src -- --ignore F841` form remains supported; arguments after
the optional separator are forwarded without being interpreted as Wuff options.
Default output lists the absolute paths of all analysed files, sorted and without
duplicates, before the usual summary. It includes passing and failing files and
respects Ruff's exclusions. Output follows pytest's verbose style: each path
is followed by `PASSED` or `FAILED` and a progress percentage. Failed files are
listed in a separate `FAILURES` section with all Ruff codes, messages and
locations, source excerpts, caret markers, secondary annotations and available
fix guidance. Wuff obtains this detailed text from Ruff's native `full` output,
including its summary of safe fixable violations and hidden unsafe fixes;
it does not apply the suggested fixes. A short failure summary and session totals
follow, with Ruff's fixability guidance repeated beneath the final session totals.
Both the diagnostic details and final fix guidance explicitly identify Ruff as
their source: suggested fix options apply to `ruff check`, while Wuff stays read-only.
Bare fix flags in this guidance are expanded to `ruff check --fix` and
`ruff check --fix --unsafe-fixes`, so the suggested commands can be run directly.
The fixability counts come directly from Ruff rather than being calculated by Wuff.
The short failure summary lists every diagnostic beneath its failed file. Final
totals distinguish file outcomes from the total diagnostic count: one failed file
can contain multiple diagnostics while remaining a single JUnit testcase. Statuses are
green or red respectively in an interactive terminal.
Ruff's fix help, fixability counts and final fix-guidance block are green.
Redirected output remains plain text, and setting `NO_COLOR` disables colour.
Each scan begins with a pytest-style session header: platform, Python/Wuff/Ruff
versions, interpreter, working directory (`rootdir`), configuration mode,
directories containing discovered files (`testpaths`), forwarded arguments,
read-only mode, and the absolute JUnit XML destination. Exact Ruff commands
include caller parameters and Wuff's read-only/output flags.
Each command is labelled by purpose (`ruff [show files]`, `ruff [json]`,
`ruff [full]`) and includes its elapsed time rounded to one decimal place,
for example `(0.1 s)`. `collected` counts
the files actually discovered by Ruff. Automatic configuration is labelled as
Ruff's per-file discovery; explicit `--config` values and `--isolated` are shown
without assuming one configuration file applies to the whole scan. The generated
report footer identifies JUnit XML and its absolute path.
Incomplete scans report their tooling error instead
of claiming files were analysed.
`--version` prints Wuff's version followed by the output of `ruff --version` on
the next line when Ruff is available. If Ruff is absent or its version command
fails, Wuff's version is still printed successfully. Neither a scan nor a report
is generated. `--verbose` and `-v` now pass through to Ruff and control Ruff's
logging, rather than Wuff's file listing.
The report destination must end in `.xml`. Paths with spaces are supported;
quote them in your shell. Prefix paths beginning with `-` or `@` with `./`.
stdin, argfiles and filenames containing newline characters are not supported.

Ruff arguments are forwarded unchanged, including options introduced
by future Ruff releases. Ruff validates option names, values and combinations;
Wuff does not maintain a list of supported lint settings.

Wuff rejects execution modes that conflict with its reporting contract: fixing
and adding noqa comments, watch/diff modes, output redirection, alternate output
modes, discovery/settings inspection, help/version and exit-status overrides.
Their short aliases and bundles are also rejected. Argfiles and another `--`
separator are rejected because they could conceal or bypass these controls.
Before rejecting these options, Wuff runs read-only file discovery with the
conflicting modes removed, retaining the caller's lint settings and exclusions.
Every discovered file is included as skipped alongside a tooling error; these
files are not reported as passing because validation did not complete. Discovery
itself can still fail, for example when Ruff is missing or configuration is invalid.
This small execution-mode guard may need updating if Ruff introduces new modes
that change files or replace the diagnostic scan; ordinary new lint options need
no Wuff update.

`RUFF_OUTPUT_FILE` is removed only from the Ruff subprocess environment, and
JSON output is selected explicitly. Other Ruff environment settings are inherited.
Ruff's normal cache behaviour is retained; pass `--no-cache` if required.

Ruff performs discovery and JSON validation in two calls using the same paths and
configuration options. When violations are found, a third read-only call renders
Ruff's native `full` output for the terminal; the JSON results remain the source
of the per-file outcomes and raw diagnostics in JUnit. Keep the source tree and configuration stable during a
scan. Results include files discovered by Ruff plus any additional filenames in
its diagnostics (for example, file access errors). Ruff normally reports syntax
errors as violations; Wuff preserves these without inventing rule codes.

## Exit codes and reports

| Code | Meaning |
| --- | --- |
| 0 | Scan completed without violations, including an empty scan |
| 1 | Ruff reported violations |
| 2 | Tooling, argument, configuration or report-writing error |

The report is written before returning 1 or 2. Tool errors get a separate JUnit
error testcase; discovered files without completed results are skipped rather
than marked as passing. No matches produces a zero-test suite. Each failed file
has one failure containing its complete JSON diagnostics; the summary includes
codes, messages and starting row/column. Report paths use forward slashes and
are relative to the working directory where possible.

When a Ruff command fails to execute successfully, Wuff prints an `ERRORS`
section with Ruff's explanation and a final error summary, then exits with code
2. Discovered files without diagnostics are shown as `SKIPPED` because the scan
did not complete.

Invalid Wuff arguments or a non-XML destination produce an error in the default
`TEST-ruff.xml`. If the report cannot be written, or its destination is a scanned
source file, Wuff returns 2 and reports the problem on stderr. A report cannot be
guaranteed in those cases. Help and version commands do not create reports.

## Azure DevOps

Install Ruff separately, then invoke Wuff in your existing script step.
The default report name matches the Publish Test Results task's built-in
`**/TEST-*.xml` discovery pattern and its default format is JUnit, so the
publishing step needs only:

```yaml
- task: PublishTestResults@2
  condition: succeededOrFailed()
```

Keep test reports under the pipeline's default working directory. The Wuff
script's exit code fails the scan step when appropriate; the publish task runs
afterward to expose per-file results. The same task also finds `TEST-pytest.xml`.
See the [official task reference](https://learn.microsoft.com/en-us/azure/devops/pipelines/tasks/reference/publish-test-results-v2?view=azure-pipelines)
for its defaults, and [Ruff configuration](https://docs.astral.sh/ruff/configuration/)
for file discovery and caller configuration semantics.

## CI examples

Copy and adapt the examples in `examples/ci`:

| Platform | Example | Report handling |
| --- | --- | --- |
| Azure DevOps | [azure-pipelines.yml](examples/ci/azure-pipelines.yml) | Native test results, published after success or failure |
| GitHub Actions | [github-actions.yml](examples/ci/github-actions.yml) | Downloadable JUnit artifact, uploaded even after failure |
| GitLab CI | [gitlab-ci.yml](examples/ci/gitlab-ci.yml) | Native JUnit test results and downloadable XML |

The examples install Wuff from this checked-out repository (`pip install .` or
`uv pip install .`) and install Ruff separately. For a consuming repository,
replace `.` in the installation command with your built Wuff wheel path or an
available internal package reference. Wuff has not been published to a registry.
Run `wuff .` from the repository you want to inspect so Ruff resolves that
project's configuration. To pass caller options, use, for example,
`wuff . -- --config ruff.toml`.

Each example preserves Wuff's exit code: violations fail the scan while the
report is still collected. Azure's defaults discover `TEST-ruff.xml` as JUnit;
see its [task reference](https://learn.microsoft.com/en-us/azure/devops/pipelines/tasks/reference/publish-test-results-v2?view=azure-pipelines).
GitHub's example stores the XML as a [workflow artifact](https://docs.github.com/en/actions/tutorials/store-and-share-data);
it does not add a JUnit results viewer. GitLab's `artifacts:reports:junit`
enables its [pipeline and merge-request test reports](https://docs.gitlab.com/ci/testing/unit_test_reports/).
These reports describe file-level lint results, not executable-line test coverage.

## Continuous integration

[GitHub Actions CI](.github/workflows/ci.yml) runs on pushes, pull requests and
manual dispatch. It installs uv before the Python commands and tests all 12
combinations of Python 3.11–3.14 and Linux, Windows and macOS.

Each job installs the package with its development dependencies, runs unit and
integration tests as separate steps, then inspects the application code and tests
with Wuff. Ruff is pinned to
0.15.1 in CI so diagnostic assertions are reproducible; this does not change
the package's supported Ruff range. Intentional failures in `tests/failures`
are excluded from the CI lint scan and remain covered by the integration tests.
`TEST-unit.xml`, `TEST-integration.xml`, `TEST-ruff.xml` and coverage XML are
retained for 14 days, including when checks fail. Integration coverage is appended
to unit coverage so `coverage.xml` includes both suites.

After all test jobs pass, one build job creates the wheel and source archive,
installs the wheel and checks `wuff --version`. The distributions are retained
as downloadable artifacts for 14 days. The workflow does not publish packages.

## Develop

To inspect Wuff's application code and tests, run
`wuff src/dullcheck tests/unit tests/integration`.
The deliberately failing manual samples in [tests/failures](tests/failures/README.md)
are inspected separately with `wuff tests/failures`; scanning all of `tests` includes
them and is expected to fail. CI selects application code and tests so deliberate
sample failures do not fail its lint step. Syntax errors are lint failures:
Wuff returns 1 and records Ruff's diagnostics in a failed per-file testcase in
`TEST-ruff.xml`. The pytest suite tests Wuff's behaviour against fixtures; running
pytest alone does not lint the repository. CI runs both suites and the Wuff scan,
retaining a separate JUnit report for each.

When deliberately breaking Wuff's own source, run a working, non-editable
installation of Wuff to inspect the working tree. An editable installation that
imports the broken module cannot start and therefore cannot produce lint results.
Likewise, installing a broken revision into CI can prevent Wuff from starting;
self-inspection of such revisions requires an independently installed working
Wuff build.

Open this folder in VS Code and select the `.venv` interpreter. Python extension
recommendations and pytest discovery settings are provided in `.vscode`.

```sh
python -m pytest
python -m pytest -m unit --junitxml=TEST-unit.xml
python -m pytest -m integration --junitxml=TEST-integration.xml --cov-append
python -m mypy --junit-xml TEST-mypy.xml
python -m pylint src/dullcheck/wuff --output-format=text,junit:TEST-pylint.xml
python -m ruff check src/dullcheck tests/unit tests/integration --no-fix --no-fix-only --output-format junit --output-file TEST-ruff-native.xml
wuff src/dullcheck tests/unit tests/integration
python -m pip wheel --no-deps --wheel-dir dist .
```

`python -m pytest` runs both suites and produces `TEST-pytest.xml` and
`coverage.xml`. Test modules carry registered `unit` or `integration` pytest
markers, so `pytest -m unit` and `pytest -m integration` select the appropriate
tests. Strict marker checking catches misspelled or unregistered markers.
The suite commands above can be run separately; use
`--cov-append` on the second run to retain the first suite's coverage.

Install `.[dev]` to get pinned mypy, Pylint, Ruff and test tools. CI runs strict
mypy and Pylint against the application, and Ruff against the application and
test suites. Mypy resolves the local `dullcheck` namespace from `src`; deliberately
invalid samples in `tests/failures` are excluded from these checks.

Every matrix job runs all six validators even if an earlier validator fails:
mypy, Pylint, native Ruff, unit tests, integration tests and Wuff. Their exit
codes remain failures; there is no `continue-on-error`. Each writes a distinct
JUnit report. Native Ruff uses `TEST-ruff-native.xml`, while Wuff retains its
per-file report at `TEST-ruff.xml`.

Each validator runs as a separate GitHub Actions step. The native JUnit reports
and coverage file are uploaded together in each matrix job's `results-*`
artifact, including when validation fails. The final `Validation` job requires
all matrix jobs to succeed; distribution builds depend on that gate. To require
validation before merging, select `Validation` as a required status check in the
repository's branch rules.

| Directory | Scope |
| --- | --- |
| `tests/unit` | Library behaviour, with Ruff lookup mocked and all unregistered subprocesses blocked by pytest-subprocess |
| `tests/integration` | Real Wuff/Ruff processes against temporary projects and copies of the checked-in failure samples; verifies zero, single and multiple diagnostics against Ruff's JSON output |
| `tests/failures` | Deliberately failing manual samples, outside pytest's default test paths |

Unit tests do not require a Ruff executable. Tests of the runner register fake
process responses; unregistered external commands fail the test. Integration
tests preserve real process execution. CI
installs Ruff explicitly and tests all combinations of Python 3.11–3.14 and
Linux, Windows and macOS. Wuff's code is split across `cli.py` (`argparse` and exit
codes), `runner.py` (Ruff execution) and `reporting.py` (JUnit translation).
