<!-- pyml disable-next-line MD033,MD041 -->
<img src="images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

# /dev/dull · Wcheckov

Wcheckov runs Checkov's built-in Terraform security policies and reports each
selected `.tf` source file in the terminal and JUnit XML. Install Checkov
separately and make its executable available on `PATH`:

```sh
uv tool install --python 3.13 "checkov==3.4.18"
```

This matches CI and the container. Checkov runs in its own environment so its
`packaging<24` requirement can coexist with the workspace's newer
`packaging`. The Wcheckov wrapper runs on Python 3.11–3.14.

```sh
wcheckov .
wcheckov infrastructure --check CKV_AWS_24
wcheckov infrastructure -o reports/TEST-wcheckov.xml
devdull-python --check wcheckov
```

Directories are searched recursively for `.tf` source files. Hidden
directories and `node_modules` are excluded from directory discovery.
Select explicit files to limit the Checkov analysis to those inputs.
Local policy evaluation uses the selected sources in one Checkov graph.
The scan does not deploy infrastructure, modify source files, download
external modules or upload results.

The terminal shows the Checkov command, elapsed time, per-file results,
findings with source excerpts, and remediation links when the backend
supplies them. `TEST-wcheckov.xml` contains one testcase per file. Exit codes
are `0` for a clean scan, `1` for findings or Terraform parsing errors, and
`2` for tooling errors. See the
[analysis tool validation template](ANALYSIS_TOOL_VALIDATION.md).

## Change Log

### 1.0.0-rc.2

- Updated package identities, native Git hooks, and release automation.
- Refreshed backend compatibility and release verification.

### 1.0.0-rc.1

- Initial release candidate
