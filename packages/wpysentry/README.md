# `devdull.wpysentry`

`wpysentry` wraps PySentry with per-project pytest-style results and JUnit XML.

```sh
wpysentry .
wpysentry --config .pysentry.toml path/to/project
wpysentry -o reports/TEST-dependencies.xml path/to/project
wpysentry --version
```

The default report is `TEST-wpysentry.xml`. Each `pyproject.toml` found under
the requested directory gets a separate terminal result and JUnit testcase.
Pass a specific project directory to limit discovery to that subtree. When a
workspace already has a shared `uv.lock`, Wpysentry reads the lockfile directly
and audits the root and members with their own locked dependencies.
Projects using `pip.lock`, `Pipfile.lock`, `poetry.lock`, `requirements.txt`,
or `pylock*.toml` are also discovered and passed to PySentry unchanged.

Per-project reporting does not require the `uv` command. PySentry uses each
project's lockfile when available. For projects without a lockfile, configure
`[resolver]` with `type = "pip-tools"` in `.pysentry.toml` to use an installed
`pip-tools` resolver.

PySentry's configuration controls which findings cause failure. The full
audit JSON is retained in failed testcases. A partial or failed audit skips
that project and produces a tooling error while other projects finish.

PySentry normally queries external advisory services and may resolve
dependencies over the network. Its configuration and privacy implications
should be reviewed before auditing a project. Tests use synthetic responses
without sending project dependency information to external services.

The supported PySentry distribution is `pysentry-rs` 0.5.x; version 0.5.0 is
the minimum for the JSON partial-scan and failure-policy fields used here.

## Optional orchestration

Run this wrapper with its defaults alongside other installed tools using
`devdull run wpysentry`. See the [controller guide](../dull/README.md) for
discovery, tool selection and execution.

PySentry warnings and findings below the configured failure threshold remain
non-failing, but are shown in the warnings summary and retained with the native
audit in the project testcase's JUnit `system-out`.
