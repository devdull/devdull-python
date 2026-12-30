# /dev/dull · Wterraform

<!-- pyml disable-next-line MD033 -->
<img src="images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

`wterraform` combines read-only `terraform fmt` checks and TFLint into the shared
pytest-style CLI output and **one JUnit testcase per file**, including passes.
Formatting and lint findings for the same file share one failure with all details.

## Install and use

Requires Python 3.11–3.14 and the `terraform` and `tflint` executables on `PATH`.
These native tools are installed separately, not through pip. Tested with
Terraform 1.17.2 and TFLint 0.66.0. From the workspace root:

```sh
uv sync --all-packages --all-groups
uv run wterraform --version
uv run wterraform iac/
uv run wterraform main.tf environments/staging.tfvars
uv run wterraform -c .tflint.hcl -o reports/TEST-terraform.xml iac/
uv run devdull-python --check wterraform
```

The default path is the current directory; the default report is
`TEST-wterraform.xml`. Exit codes are **0** clean, **1** findings, **2** incomplete
scan or tooling/configuration error. Incomplete scans mark unchecked files skipped
and add a tooling-error testcase.

## What gets checked

- Directories are searched recursively for `.tf`, `.tfvars` and `.tfvar` files.
  `.terraform`, `.git` and `.venv` directories are excluded from recursion.
- `terraform fmt -check -write=false -diff -no-color` checks each native file.
  The `.tfvar` spelling is accepted by passing its contents through fmt's stdin.
- TFLint checks each module directory with its own configuration, or the explicit
  `-c` configuration. Selecting one file includes sibling Terraform inputs in
  the audit because TFLint reads the entire module.
- Each variable file is also passed separately with `--var-file`, so alternative
  environment files are checked without merging them into one environment.
  Repeated identical lint diagnostics are collapsed.
- `.tf.json` and `.tfvars.json` inputs are included for TFLint; Terraform fmt
  does not support JSON formatting and is not applied to those files.

TFLint's child-module traversal is disabled: discovered module directories are
checked individually and audited explicitly. No rule selection is imposed.
Source syntax errors are file failures; malformed tool output, configuration
errors and missing plugins are tooling errors. Original TFLint JSON and Terraform
formatting/syntax output are retained in each file's diagnostics.

Wterraform does not apply fixes, run Terraform init/plan/apply, or install TFLint
plugins. Install any plugins your TFLint configuration requires before scanning.

## Tests and samples

```sh
uv run python -m pytest packages/wterraform/tests
uv run wterraform packages/wterraform/tests/failures
```

The [samples](tests/failures/README.md) deliberately contain formatting, lint and
syntax failures. Integration tests run the real tools and verify source files
remain unchanged; unit tests use fake subprocess responses.

[Controller guide](docs/dull.md) · [Workspace setup](WORKSPACE.md) · [MIT License](LICENSE)

## Change Log

### 1.0.0-rc.2

- Updated package identities, native Git hooks, and release automation.
- Refreshed backend compatibility and release verification.

### 1.0.0-rc.1

- Initial release candidate
