<!-- pyml disable-next-line MD033,MD041 -->
<img src="images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

# Wmypy

`wmypy` runs mypy with per-file terminal results and a JUnit report. It uses
mypy's configuration and its file-completion callbacks to report both clean
files and findings. With no paths, it uses mypy's configured targets or scans
the working directory. It does not write mypy caches or backend reports.
The wrapper uses mypy 2.4.1 for its source and diagnostic callbacks. Mypy still
applies its module naming rules, including when two paths resolve to the same
module name.

```sh
wmypy --version
wmypy
wmypy --strict src -o TEST-wmypy.xml
devdull-python --check wmypy
```

`--version` emits JSON with the installed mypy version. Other options include
`--config-file`, `--python-version`, and the common `--platform` selector for
configuration folders. See the [validation template](ANALYSIS_TOOL_VALIDATION.md)
for the terminal and JUnit contract. The exit codes are `0` for a clean scan,
`1` for findings, and `2` if analysis or report generation could not complete.

## Change Log

### 1.0.0-rc.2

- Updated package identities, native Git hooks, and release automation.
- Refreshed backend compatibility and release verification.

### 1.0.0-rc.1

- Initial release candidate
