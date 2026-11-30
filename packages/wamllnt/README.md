<img src="../../images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

# /dev/dull · Wamllnt

`dev.dull.wamllnt` provides the /dev/dull `wamllnt` wrapper for `yamllint`.
It writes a JUnit testcase for every YAML file
scanned. It reports the wrapper and linter versions together.

```sh
wamllnt .
wamllnt --config .yamllint.yaml config/
wamllnt -o reports/TEST-yaml.xml src/
wamllnt --version
```

The default report is `TEST-wamllnt.xml`. Configuration is passed to yamllint
with its `-c` option. The wrapper scans read-only; any reported warning or error
marks that file as failed.
Terminal output follows Wuff's pytest-style session and per-file progress,
followed by failure details, the report location, and outcome totals.

`yamllint` 1.29.0 is the minimum supported version. That release introduced the
`--list-files` command used to discover exactly which files the configured
linter will scan.

## Optional orchestration

Run this wrapper with its defaults alongside other installed tools using
`dull run wamllnt`. See the [controller guide](../dull/README.md) for
discovery, tool selection and execution.
