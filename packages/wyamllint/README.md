<img src="../../images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

# /dev/dull · Wyamllint

`devdull.wyamllint` provides the /dev/dull `wyamllint` wrapper for `yamllint`.
It writes a JUnit testcase for every YAML file
scanned. It reports the wrapper and linter versions together.

```sh
wyamllint .
wyamllint --config .yamllint.yaml config/
wyamllint -o reports/TEST-yaml.xml src/
wyamllint --version
```

The default report is `TEST-wyamllint.xml`. Configuration is passed to yamllint
with its `-c` option. Read-only scans preserve yamllint's warning and error
levels. Warning-only files pass and retain their warnings in the terminal and
JUnit. An error marks its file as failed. Recursive scans skip build outputs
and virtual environments. The terminal shows the timed discovery and lint
commands, per-file results, and the report location.

`yamllint` 1.29.0 is the minimum supported version. That release introduced the
`--list-files` command used to discover exactly which files the configured
linter will scan.

## Optional orchestration

Run this wrapper with its defaults alongside other installed tools using
`devdull run wyamllint`. See the [controller guide](../dull/README.md) for
discovery, tool selection and execution.
