# `dev.dull.wcodespell`

`wcodespell` wraps codespell with per-file pytest-style results and JUnit XML.

```sh
wcodespell .
wcodespell --config .codespellrc src/
wcodespell --config pyproject.toml docs/
wcodespell -o reports/TEST-spelling.xml src/
wcodespell --version
```

The default report is `TEST-wcodespell.xml`. INI and TOML configurations,
including skip rules, hidden-file selection, and ignored words, are passed to
codespell. Binary and skipped files are excluded from the per-file results.
Wcodespell also excludes `TEST-*.xml` files automatically, including reports
from previous runs; no configuration is needed for them. If a custom report
uses another name and is within a scanned directory, add it to the codespell
`skip` configuration or place it outside the scanned paths.
Scans are read-only: configuration that enables writing or interactivity is
rejected. Filename checking, context, count, and summary options are not
supported because they do not produce per-file line diagnostics. The wrapper
uses column 1 because codespell reports line numbers but not columns.

Codespell 2.4.1 is the minimum supported version. The dependency is restricted
to the 2.4 series because its configuration and file-discovery helpers are
used to identify passing files; codespell does not provide a file-list command.
Codespell is a separate GPL-2.0-only dependency.

## Optional orchestration

Run this wrapper with its defaults alongside other installed tools using
`dull run wcodespell`. See the [controller guide](../dull/README.md) for
discovery, tool selection and execution.

Native warnings associated with a scanned file appear in the warnings summary
and in that file testcase's JUnit `system-out`; they do not become spelling failures.
