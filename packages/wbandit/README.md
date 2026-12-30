<!-- pyml disable-next-line MD033,MD041 -->
<img src="images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

# `devdull.wbandit`

`wbandit` wraps Bandit with per-file pytest-style results and JUnit XML.
The output includes the discovered paths, the timed Bandit command, and one
status row per file. Findings include Bandit's source excerpts and rule links
when available. See the [default validation template](ANALYSIS_TOOL_VALIDATION.md).

```sh
wbandit .
wbandit --config bandit.yaml src/
wbandit --config pyproject.toml src/
wbandit -o reports/TEST-security.xml src/
wbandit --include-virtualenvs .
wbandit --version
```

The default report is `TEST-wbandit.xml`. Wbandit automatically uses a
`[tool.bandit]` table in the working directory's `pyproject.toml`.
Use `--config` to select a different INI, YAML or TOML file. Scans are read-only.
Any Bandit finding marks its source file as failed. Files Bandit cannot analyze are reported as
skipped alongside a tooling error rather than as passes.
The process returns `0` for a clean scan, `1` for findings and `2` for a
tooling or configuration error.
Directories named `.venv*`, `venv`, `.env`, or `env` are excluded by default;
use `--include-virtualenvs` to include them.
Recursive scans also skip `build` and `dist` directories.

The minimum supported Bandit version is 1.9.1. Earlier releases tested did not
reliably scan on Python 3.14.

## Optional orchestration

Run this wrapper with its defaults alongside other installed tools using
`devdull-python --check wbandit`. See the [controller guide](docs/dull.md) for
discovery, tool selection and execution.

## Change Log

### 1.0.0-rc.2

- Updated package identities, native Git hooks, and release automation.
- Refreshed backend compatibility and release verification.

### 1.0.0-rc.1

- Initial release candidate
