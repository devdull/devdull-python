<!-- pyml disable-next-line MD033,MD041 -->
<img src="images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

# `devdull.wcodespell`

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
Recursive scans skip build outputs and virtual environments.
Wcodespell also excludes `TEST-*.xml` files automatically, including reports
from previous runs; no configuration is needed for them. If a custom report
uses another name and is within a scanned directory, add it to the codespell
`skip` configuration or place it outside the scanned paths.
Scans are read-only: configuration that enables writing or interactivity is
rejected. Filename checking, context, count, and summary options are not
supported because they alter the per-file diagnostics.

The terminal shows the discovered paths, the timed command, the replacement
suggestions and the original spelling in context. Codespell reports a line
number. Wcodespell underlines the word only if it can find a unique occurrence
on that line. Repeated occurrences retain their line-level diagnostics.

Codespell 2.4.3 is the minimum supported version. Wcodespell runs one native
scan and observes its text open calls, including files with no findings.
Codespell lacks a public file-list command, so the wrapper uses private 2.4
scanner hooks. An incomplete scan can report only the files the scanner reached.
Completed files keep their results if a later file cannot be read.
Codespell is a separate GPL-2.0-only dependency.

## Optional orchestration

Run this wrapper with its defaults alongside other installed tools using
`devdull-python --check wcodespell`. See the [controller guide](docs/dull.md) for
discovery, tool selection and execution.

Native warnings associated with a scanned file appear in the warnings summary
and in that file testcase's JUnit `system-out`; they do not become spelling failures.

## Change Log

### 1.0.0-rc.2

- Updated package identities, native Git hooks, and release automation.
- Refreshed backend compatibility and release verification.

### 1.0.0-rc.1

- Initial release candidate
