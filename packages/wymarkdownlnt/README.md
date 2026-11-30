# `dev.dull.wymarkdownlnt`

`wymarkdownlnt` wraps PyMarkdown and writes a JUnit testcase for every Markdown
file scanned. It reports the wrapper and linter versions together.

```sh
wymarkdownlnt .
wymarkdownlnt --config .pymarkdown.json docs/
wymarkdownlnt -o reports/TEST-markdown.xml README.md docs/
wymarkdownlnt --version
```

The default report is `TEST-wymarkdownlnt.xml`. Configuration is passed to the
PyMarkdown API before discovering or scanning files. Scans are read-only; each
rule or pragma failure marks its file as failed.
Terminal output follows Wuff's pytest-style session and per-file progress,
followed by failure details, the report location, and outcome totals.

PyMarkdown's API was introduced in `pymarkdownlnt` 0.9.12; 0.9.13 is the
minimum supported version because it adds YAML configuration-file support.

## Optional orchestration

Run this wrapper with its defaults alongside other installed tools using
`dull run wymarkdownlnt`. See the [controller guide](../dull/README.md) for
discovery, tool selection and execution.
