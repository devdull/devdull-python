# `dev.dull.wysentry`

`wysentry` wraps PySentry with per-project pytest-style results and JUnit XML.

```sh
wysentry .
wysentry --config .pysentry.toml path/to/project
wysentry -o reports/TEST-dependencies.xml path/to/project
wysentry --version
```

The default report is `TEST-wysentry.xml`. Each invocation audits one project
directory and reports one testcase for that project. PySentry's configuration
controls which findings cause failure; the full audit JSON is retained in
failed testcases. A partial or failed audit is reported as a tooling error and
the project is skipped, never passed.

PySentry normally queries external advisory services and may resolve
dependencies over the network. Its configuration and privacy implications
should be reviewed before auditing a project. Tests use synthetic responses
without sending project dependency information to external services.

The supported PySentry distribution is `pysentry-rs` 0.5.x; version 0.5.0 is
the minimum for the JSON partial-scan and failure-policy fields used here.

## Optional orchestration

Run this wrapper with its defaults alongside other installed tools using
`dull run wysentry`. See the [controller guide](../dull/README.md) for
discovery, tool selection and execution.

PySentry warnings and findings below the configured failure threshold remain
non-failing, but are shown in the warnings summary and retained with the native
audit in the project testcase's JUnit `system-out`.
