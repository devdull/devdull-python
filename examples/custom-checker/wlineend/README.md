# Wlineend custom checker sample

This independently installable package demonstrates a read-only `/dev/dull`
checker. It reports top-level, visible UTF-8 `.txt` files whose final line
does not end in a newline.

The package uses the shared `devdull` namespace:

```text
src/
  devdull/
    wlineend/
      __init__.py
      __main__.py
      cli.py
      plugin.py
      reporting.py
      runner.py
```

`devdull` has no `__init__.py`; it is an implicit namespace shared with the
other `devdull.*` distributions.

## Install

From the repository root, install the workspace packages and then the sample:

```sh
uv sync --all-packages --all-groups
uv pip install --editable examples/custom-checker/wlineend
```

## Try it

Create a temporary directory containing a passing file and a finding:

```sh
mkdir /tmp/wlineend-demo
cd /tmp/wlineend-demo
printf 'ready\n' > good.txt
printf 'missing newline' > bad.txt
wlineend
devdull-python --check wlineend --output-dir ./reports
```

The command exits `1` because `bad.txt` has a finding. Both files appear in the
terminal output and in `TEST-wlineend.xml` (or the report under `reports/`).
After adding the missing newline, the command exits `0`.

It also supports `wlineend --pre-commit` and declares
`supports_pre_commit=True` plus `pre_commit_suffixes=(".txt",)` in its plugin
descriptor. The CLI reads that descriptor, so `devdull-python --pre-commit` and the
standalone command use one file-selection policy. Add package-specific
`pre_commit_excludes` and `supports_line_length` only when applicable.

An invalid UTF-8 file produces exit `2`, a tooling-error case, and skipped
JUnit cases for files that were discovered but not completed.

## Verify the sample

```sh
uv run python -m pytest examples/custom-checker/wlineend/tests
uv run python -m ruff check examples/custom-checker/wlineend
uv run python -m mypy \
  --config-file examples/custom-checker/wlineend/pyproject.toml \
  examples/custom-checker/wlineend/src
```

## Change Log

### 1.0.0-rc.2

- Updated package identities, native Git hooks, and release automation.
- Refreshed backend compatibility and release verification.

### 1.0.0-rc.1

- Initial release candidate
