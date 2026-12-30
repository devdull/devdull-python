# /dev/dull · Wjson

<!-- pyml disable-next-line MD033 -->
<img src="images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

`wjson` validates JSON files read-only and audits every file using the suite's
pytest-style terminal output and one JUnit testcase per file. It uses Python's
standard-library JSON parser; no external linter, schemas or style rules are needed.

## Use

From the workspace root after `uv sync --all-packages --all-groups`:

```sh
uv run wjson
uv run wjson config/ settings.json
uv run wjson --fail-on-duplicate-keys
uv run wjson --duplicate-keys allow
uv run wjson -o reports/TEST-json.xml config/
uv run devdull-python --check wjson
```

Requires Python 3.11–3.14. By default, the current directory is searched
recursively for `.json` files (case-insensitive). Git metadata, virtual
environments and Terraform's downloaded-module cache are excluded. Explicit file
paths and directories are supported. The default report is `TEST-wjson.xml`.

For a directory of generated JSON, pass the directory once so Wjson validates
the files in one process and writes a single per-file report. Clean JSON is
parsed once. Wjson scans for exact source offsets only when it finds a duplicate
key or a non-JSON constant.

## Validation and duplicate keys

Malformed syntax, trailing commas, comments and the non-JSON constants `NaN`,
`Infinity` and `-Infinity` fail validation. UTF-8 JSON is supported, including an
optional UTF-8 BOM. Arrays, scalar values and arbitrarily large numeric literals
are accepted when their JSON syntax is valid. Parser nesting limits are reported
as tooling errors rather than declaring the payload invalid.

Duplicate keys are checked within each object, including nested objects and
escaped equivalents such as `"name"` and `"\u006eame"`. Reusing a key in a different
object is valid. Choose the duplicate-key policy:

<!-- pyml disable line-length -->
| Option | Behaviour |
| --- | --- |
| Default / `--duplicate-keys warn` | Warn, but keep the file passing |
| `--duplicate-keys error` / `--fail-on-duplicate-keys` | Fail the file |
| `--duplicate-keys allow` | Do not fail on duplicates; warn that enforcement was skipped |
<!-- pyml enable line-length -->

Diagnostics identify the repeated key's line and column and where it first
appeared, with guidance to remove or rename it. Wjson does not choose which value
to keep or modify the source. For example:

<!-- pyml disable line-length -->
```text
duplicate-key: "enabled" repeated; first defined at 2:3. Remove or rename the duplicate key. (8:3)
```
<!-- pyml enable line-length -->

The terminal includes a warnings summary. JUnit keeps warning-only files passing,
with warning details and structured JSON in each testcase's `system-out`.
Error-mode duplicates and syntax errors appear in the file's failure instead.

With `--duplicate-keys allow`, detected duplicates remain visible in the terminal
and the file's JUnit `system-out`, with `policy: allow` and `check_status: skipped`
in their structured diagnostics. The file is not marked wholly skipped: its JSON
syntax was still checked. JUnit `<skipped>` is reserved for files whose validation
could not complete.

Exit **0** means all files passed (warnings are allowed), **1** means validation
failed, and **2** means a tooling, path or report-writing error prevented completion.
Incomplete scans mark unchecked files skipped and add a tooling-error testcase.

[Samples](tests/failures/README.md) · [Controller guide](docs/dull.md) · [Workspace setup](WORKSPACE.md) · [MIT License](LICENSE)

## Change Log

### 1.0.0-rc.2

- Updated package identities, native Git hooks, and release automation.
- Refreshed backend compatibility and release verification.

### 1.0.0-rc.1

- Initial release candidate
