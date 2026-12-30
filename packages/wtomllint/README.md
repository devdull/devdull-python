<!-- pyml disable-next-line MD033,MD041 -->
<img src="images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

# /dev/dull · Wtomllint

`wtomllint` uses [tomllint](https://pypi.org/project/tomllint/) to validate TOML
syntax. It lists every selected file, with source locations for findings when
tomllint supplies them, and writes one JUnit testcase per file.

```sh
wtomllint
wtomllint pyproject.toml -o reports/TEST-wtomllint.xml
wtomllint --version
devdull-python --check wtomllint
```

With no paths it scans the working directory recursively. Platform folders
use the shared `--platform` settings. Generated directories and virtual
environments are skipped during discovery. `--pre-commit` checks TOML files
selected from the latest commit.

The default report is `TEST-wtomllint.xml`. Exit codes are `0` for a clean scan,
`1` for invalid TOML, and `2` for a tooling error. `--version` emits JSON with
the wrapper and tomllint package versions.

## Change Log

### 1.0.0-rc.2

- Updated package identities, native Git hooks, and release automation.
- Refreshed backend compatibility and release verification.

### 1.0.0-rc.1

- Initial release candidate
