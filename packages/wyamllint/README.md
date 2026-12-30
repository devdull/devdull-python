# /dev/dull · Wyamllint

<!-- pyml disable-next-line MD033 -->
<img src="images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

`devdull.wyamllint` provides the /dev/dull `wyamllint` wrapper for `yamllint`.
It writes a JUnit testcase for every YAML file
scanned. It reports the wrapper and linter versions together.

```sh
wyamllint .
wyamllint --config .yamllint.yaml config/
wyamllint -o reports/TEST-yaml.xml src/
wyamllint --version
```

The default report is `TEST-wyamllint.xml`. `--config` selects a yamllint
configuration file. Otherwise, Wyamllint uses the nearest `[tool.yamllint]`
table from the working directory through the Git repository root, if present.
When it finds no table, yamllint uses its native configuration lookup. The
session header shows the resolved configuration. Read-only scans preserve
warning and error levels. Warning-only files pass and retain their warnings
in the terminal and JUnit. An error marks its file as failed. Recursive scans
skip build outputs and virtual environments. The terminal shows the timed
discovery and lint commands, per-file results, and the report location.

`yamllint` 1.29.0 is the minimum supported version. That release introduced the
`--list-files` command used to discover exactly which files the configured
linter will scan.

## Optional orchestration

Run this wrapper with its defaults alongside other installed tools using
`devdull-python --check wyamllint`. See the [controller guide](docs/dull.md) for
discovery, tool selection and execution.

## Change Log

### 1.0.0-rc.2

- Updated package identities, native Git hooks, and release automation.
- Refreshed backend compatibility and release verification.

### 1.0.0-rc.1

- Initial release candidate
