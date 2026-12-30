<!-- pyml disable-next-line MD033,MD041 -->
<img src="images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

# /dev/dull · Wpylint

Wpylint runs Pylint with the project's configuration and reports every file
Pylint checks, including passing files. The terminal shows the timed command,
discovered paths, statuses, source context and rule guidance. The JUnit
report defaults to `TEST-wpylint.xml`.

```sh
wpylint .
wpylint --errors-only .
wpylint src -c pyproject.toml
wpylint src --disable=all --enable=unused-import
devdull-python --check wpylint
```

Pylint discovers sources recursively and also honors its configured
exclusions. Recursive scans skip conventional virtual environment directories,
`build` and `dist`. Wpylint disables Pylint's persistent results cache. Exit
codes are `0` for clean scans, `1` for findings and `2` for tooling or
configuration errors.
Use `--errors-only` (`-E`) to focus on Pylint errors while still listing every
file it checks. The default scan follows the project's enabled rules. The
short summary lists each finding on one line, and the final rule counts show
which findings occur most often. Source markers highlight the reported columns
when Pylint supplies a span, and full messages remain in the detailed output
and JUnit.

Pylint's informational messages are shown as warnings. As with native
Pylint, project configurations and plugins should come from trusted sources.

See the [default validation template](ANALYSIS_TOOL_VALIDATION.md) and
[Pylint usage](https://pylint.readthedocs.io/en/stable/user_guide/usage/run.html).

## Change Log

### 1.0.0-rc.2

- Updated package identities, native Git hooks, and release automation.
- Refreshed backend compatibility and release verification.

### 1.0.0-rc.1

- Initial release candidate
