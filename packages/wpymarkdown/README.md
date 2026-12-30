<!-- pyml disable-next-line MD033,MD041 -->
<img src="images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

# `devdull.wpymarkdown`

`wpymarkdown` wraps PyMarkdown and writes a JUnit testcase for every Markdown
file scanned. It reports the wrapper and linter versions together.

```sh
wpymarkdown .
wpymarkdown --config .pymarkdown.json docs/
wpymarkdown -o reports/TEST-markdown.xml README.md docs/
wpymarkdown --version
```

The default report is `TEST-wpymarkdown.xml`. Configuration is passed to the
PyMarkdown API before discovering or scanning files. Recursive scans skip
build outputs and virtual environments. Scans are read-only. Each rule or
pragma failure marks its file as failed. The terminal shows the timed API
operations, per-file results, and the report location.

PyMarkdown's API was introduced in `pymarkdownlnt` 0.9.12; 0.9.13 is the
minimum supported version because it adds YAML configuration-file support.

## Optional orchestration

Run this wrapper with its defaults alongside other installed tools using
`devdull-python --check wpymarkdown`. See the [controller guide](docs/dull.md) for
discovery, tool selection and execution.

## Change Log

### 1.0.0-rc.2

- Updated package identities, native Git hooks, and release automation.
- Refreshed backend compatibility and release verification.

### 1.0.0-rc.1

- Initial release candidate
