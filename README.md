# /dev/dull

<!-- pyml disable-next-line MD033 -->
<img src="images/dullcheck-app-mark-large.png" adeflt="/dev/dull icon" width="80">

[![Build](https://github.com/dullcheck/wuff-dev/actions/workflows/ci.yml/badge.svg)](https://github.com/dullcheck/wuff-dev/actions/workflows/ci.yml)

Code checks should be routine, predictable and easy to act on.
**Shift Left. Keep It Dull.** means catching problems early, before they become
expensive surprises. Our tools provide an audit of the files analysed, including
passing files, so you can verify what was checked.

This repository is a uv workspace containing these sibling Python packages:

<!-- pyml disable line-length -->
| Package | Purpose |
| --- | --- |
| [Controller](packages/devdull-python/README.md) | Discover installed wrappers and optionally run them together with `devdull` |
| [Wruff](packages/wruff/README.md) | Read-only Ruff wrapper with per-file terminal and JUnit results |
| [Wjson](packages/wjson/README.md) | JSON validity checks with configurable duplicate-key warnings or failures |
| [Wcheckov](packages/wcheckov/README.md) | Read-only Checkov security checks for Terraform source |
| [Wterraform](packages/wterraform/README.md) | Read-only Terraform formatting and TFLint checks with per-file JUnit results |
| [Wyamllint](packages/wyamllint/README.md) | Read-only yamllint wrapper with per-file JUnit results |
| [Wtomllint](packages/wtomllint/README.md) | Read-only TOML syntax checks with per-file terminal and JUnit results |
| [Wpylint](packages/wpylint/README.md) | Read-only Pylint checks with per-file terminal and JUnit results |
| [Wmypy](packages/wmypy/README.md) | Read-only mypy checks with per-file terminal and JUnit results |
| [Wbandit](packages/wbandit/README.md) | Read-only Bandit wrapper with per-file JUnit results |
| [Wpymarkdown](packages/wpymarkdown/README.md) | Read-only PyMarkdown wrapper with per-file JUnit results |
| [Wcodespell](packages/wcodespell/README.md) | Read-only codespell wrapper with per-file JUnit results |
| [Wpysentry](packages/wpysentry/README.md) | PySentry dependency audits with per-project JUnit results |
| [`devdull.pytest`](packages/devdull-pytest/README.md) | Shared per-file JUnit reporting implementation |
| [`devdull.common`](packages/common/README.md) | Shared identity, diagnostic constants and reporting contracts |
<!-- pyml enable line-length -->

All wrappers use the shared reporting package and depend on the common
package. Each app has its own `pyproject.toml`, source directory and package
README. The controller is optional; wrappers do not depend on it.

Wrapper names use `w` followed by the backend name. For example, Ruff runs
as `wruff`, is packaged as `devdull.wruff`, and defaults to `TEST-ruff.xml`.

## Namespace packages

All distributions participate in the implicit `devdull` Python namespace.
Each workspace project owns one subtree beneath `src/devdull/`:

```text
packages/
  common/src/devdull/common/
  pytest/src/devdull/pytest/
  dull/src/devdull/orchestrator/
  wruff/src/devdull/wruff/
  wjson/src/devdull/wjson/
  ...
```

Do not add `__init__.py` to any `src/devdull` directory. It is an implicit
namespace package, allowing independently published distributions to merge
into one `devdull` import namespace when installed. Each concrete child package,
such as `src/devdull/wruff`, remains a regular Python package and contains its
own `__init__.py`.

Each package's `pyproject.toml` must use namespace-aware package discovery and
include only its owned subtree. For example:

```toml
[project]
name = "devdull.wjson"

[tool.setuptools.packages.find]
where = ["src"]
include = ["devdull.wjson*"]
namespaces = true
```

Imports and distribution names use dotted names:

```python
from devdull.wjson import __version__
from devdull.common import Tool
```

Python installation metadata is intentionally not arranged in that namespace.
Package installers normalize `.` and `-` in distribution names, so
`devdull.wjson` appears as `devdull_wjson-0.1.0.dist-info/` beside the other
`devdull_*.dist-info/` directories. In an editable uv environment, `.pth` files
and editable finders expose the source directories; a regular wheel installation
merges each distribution's modules below `site-packages/devdull/`.

Custom checkers should follow the same distribution and import layout; see
[Add a custom checker](CUSTOM_CHECKER.md).

## Workspace setup

Requires Python 3.11–3.14. From the repository root, choose either
installation method below. Both install the suite and its dependencies from the
packages' `pyproject.toml` files.

### With uv

uv creates the virtual environment and installs all workspace packages:

```sh
uv sync --all-packages --no-dev
uv run --no-dev devdull-python --list
```

### With Python and pip

Create a virtual environment:

```sh
python -m venv .venv
```

Activate it with `source .venv/bin/activate` on macOS/Linux, or
`.\.venv\Scripts\Activate.ps1` in Windows PowerShell. Then install the packages
and check the available tools:

```sh
python -m pip install ./packages/common ./packages/devdull-pytest ./packages/devdull-python ./packages/wruff ./packages/wjson ./packages/wterraform ./packages/wcheckov ./packages/wyamllint ./packages/wtomllint ./packages/wbandit ./packages/wpylint ./packages/wmypy ./packages/wpymarkdown ./packages/wcodespell ./packages/wpysentry
devdull-python --list
```

With either method, activate `.venv` as above, then run `devdull-python --check` from the
directory you want to check, or select tools with `devdull-python --check wruff wjson`.

### Pre-commit checks

Configure Git to use the repository hooks:

```sh
git config core.hooksPath .githooks
```

On Windows, Git launches the hook through Git Bash. If `pwsh` is on `PATH`, the
hook delegates to [`.githooks/pre-commit.ps1`](.githooks/pre-commit.ps1);
otherwise, it runs the equivalent commands directly through Git's shell. The
same fallback is used on macOS and Linux.

The committed [`.githooks/pre-commit`](.githooks/pre-commit) hook discovers a
system Python that satisfies the project's `requires-python` constraint and
forces uv to use the repository-local `.venv`. It then prepares the workspace
tooling:

```sh
uv sync  --all-packages --all-groups --no-editable --reinstall
```

It activates `.venv` using the platform-appropriate script and runs the checks
from that active environment without syncing again:

```sh
devdull-python --pre-commit
```

The command inspects existing files added, copied, modified, or renamed in the
staged index. It prints a deduplicated Git-style status line for every eligible file before scanning. Each capable wrapper receives its own `--pre-commit`
option and filters paths to its registered suffixes. The pre-commit controller
prints one checker-first row with completion percentage, elapsed time, coverage,
and JUnit-derived passed/failed/skipped/error/warning counts. All relevant
wrappers finish so the final aggregate includes every selected file/project.
If a selected file also has unstaged changes, the command stops. Stage the
intended contents or set aside the unstaged edits before retrying.
Detailed diagnostics remain available by running a wrapper directly.

PySentry is project-scoped. A changed root manifest or lockfile audits the
workspace root once; changed member manifests audit the affected members with
the root workspace lock. Coverage for project audits is displayed as project
counts rather than filesystem percentages.

Use `devdull-python --outdated` to check for available backend updates.

See the [standalone Git hook example](examples/githooks/README.md) for a
native Git hook configuration to copy into another codebase.

Wrappers for external Python linters install them as package dependencies.
[Wjson](packages/wjson/README.md) uses Python's standard-library JSON parser.
[Wterraform](packages/wterraform/README.md) uses separately installed Terraform
and TFLint executables. [Wcheckov](packages/wcheckov/README.md) requires the
separately installed Checkov executable. For
usage and minimum tool versions, see the [Wruff](packages/wruff/README.md),
[Wyamllint](packages/wyamllint/README.md), [Wbandit](packages/wbandit/README.md),
[Wpymarkdown](packages/wpymarkdown/README.md), and
[Wcodespell](packages/wcodespell/README.md), and
[Wpysentry](packages/wpysentry/README.md) package guides.

## Run the complete suite in Docker

The [container guide](containers/README.md) covers images for Python 3.11–3.14,
read-only project mounts and JUnit reports written to a local output directory.
The image includes all wrappers and their backends, including Terraform, TFLint and Checkov.

## Develop

Follow the [custom checker guide](CUSTOM_CHECKER.md) to add a checker to `devdull`.

Use the [default analysis tool validation template](ANALYSIS_TOOL_VALIDATION.md)
to check per-file output, JUnit reports and process exit codes for each wrapper.
Recursive Python scans allow `.github` by default. Use `--platform` on
`devdull-python --check`, `wruff`, `wbandit`, `wpylint`, or `wmypy` to select another platform.
The options are `github`, `azure-devops`, `gitlab`, and `circleci`.
For example, `devdull-python --check --platform azure-devops wruff wbandit wpylint`
includes `.azure-pipelines` and `.azuredevops`.
Scripts can set `DEVDULL_PLATFORM` for subprocesses. An explicit `--platform`
takes precedence.
Common owns the shared `Platform` enum and its folder lookup. The controller
resolves the folder list once and passes it to the selected Python scanners.
Standalone wrappers resolve the same settings through common.

Add platform-independent folder names in the working directory's
`pyproject.toml`:

```toml
[tool.devdull.discovery]
include-folders = [".platform-config"]
```

These entries allow traversal of the named dot-prefixed directories. The
wrappers still skip hidden files within them and honor backend exclusions.

To run installed tools together with their defaults, use `uv run devdull-python --check`.
Choose tools with `uv run devdull-python --check wruff wyamllint` or limit concurrency with
`uv run devdull-python --check --jobs 1`; see the
[controller guide](packages/devdull-python/README.md) for registration and availability.

The `[tool.bandit]` table in the root `pyproject.toml` excludes Wruff's
intentionally invalid Python fixture from Wbandit scans. Other Python syntax
errors remain scan errors. Normal discovery excludes build outputs, generated
`TEST-*.xml` reports, and intentional `tests/failures` fixtures where supported.
The standalone wrapper for an intentional fixture can still be invoked directly.

Ruff and Pylint receive the shared 88-character fallback. A project's TOML
configuration overrides that default. PyMarkdown and yamllint use their own
sections in the root `pyproject.toml`; PyMarkdown MD013 and yamllint
`line-length` are intentionally disabled in this repository where current
content cannot be safely wrapped.

Install development dependencies with `uv sync --all-packages --all-groups`,
then run workspace checks from the repository root:

<!-- pyml disable line-length -->
```sh
uv run python -m pytest
uv run wmypy
uv run wpylint packages/wjson/src/devdull/wjson packages/wterraform/src/devdull/wterraform packages/wcheckov/src/devdull/wcheckov packages/devdull-python/src/devdull/orchestrator packages/wruff/src/devdull/wruff packages/common/src/devdull/common packages/devdull-pytest/src/devdull/pytest packages/wyamllint/src/devdull/wyamllint packages/wtomllint/src/devdull/wtomllint packages/wbandit/src/devdull/wbandit packages/wpylint/src/devdull/wpylint packages/wmypy/src/devdull/wmypy packages/wpymarkdown/src/devdull/wpymarkdown packages/wcodespell/src/devdull/wcodespell packages/wpysentry/src/devdull/wpysentry
uv run python -m ruff check packages/wjson/src/devdull packages/wjson/tests/unit packages/wjson/tests/integration packages/wterraform/src/devdull packages/wterraform/tests/unit packages/wterraform/tests/integration packages/wcheckov/src/devdull packages/wcheckov/tests packages/devdull-python/src/devdull packages/devdull-python/tests packages/wruff/src/devdull packages/common/src/devdull packages/devdull-pytest/src/devdull packages/wyamllint/src/devdull packages/wbandit/src/devdull packages/wpymarkdown/src/devdull packages/wcodespell/src/devdull packages/wpysentry/src/devdull packages/devdull-pytest/tests packages/wyamllint/tests/integration packages/wtomllint/src/devdull packages/wtomllint/tests packages/wbandit/tests/integration packages/wpylint/src/devdull packages/wpylint/tests packages/wmypy/src/devdull packages/wmypy/tests packages/wruff/tests/unit packages/wruff/tests/integration packages/wpymarkdown/tests/integration packages/wcodespell/tests/unit packages/wcodespell/tests/integration packages/wpysentry/tests/unit
```
<!-- pyml enable line-length -->

Tests are marked `unit` or `integration`; select either with
`uv run python -m pytest -m unit` or `uv run python -m pytest -m integration`.
Package-specific tests and examples are described in each package's README.

## CI and builds

The [GitHub Actions workflow](.github/workflows/ci.yml) runs the shared checks
for Python 3.11–3.14 concurrently on Ubuntu runners. Each
`results-python-<version>` artifact collects that version's JUnit and coverage
reports. The workflow run's **Summary** shows the combined test results and
pipeline stage outcomes, including failures and missing reports. The Validation
check requires every matrix job to pass before CI
builds one `py3-none-any` wheel and one source distribution per workspace
package. CI installs those same wheels on every supported Python version and
checks their package metadata and CLI versions.

Pull requests use the dedicated [PR workflow](.github/workflows/pr.yml) for
checks only. The main branch is governed by the source-controlled
[ruleset](.github/rulesets/main.json), which requires the `Checks` job, resolved
review conversations, a strict up-to-date branch, and a squash merge. Direct
pushes, force pushes, branch deletion, merge commits, and rebase merges are
blocked. With one maintainer, the required approval count is zero so the policy
cannot deadlock self-maintained releases.

GitHub Actions workflow files and ruleset configuration can live in the
repository, but GitHub does not automatically apply repository settings. Run
the administrative script after changing policy:

```powershell
pwsh .github/scripts/configure-repository.ps1
```

The script uses authenticated `gh` CLI access and is idempotent. An administrator
must run it once from a trusted machine for new policy to take effect.

The root `project.version` is the release version. To prepare a release, update
it and each workspace member's `project.version` together, then run `uv lock`
and commit the changes before running CI. Keep inter-package dependency ranges
compatible with that release. For example, the Git tag `v1.0.0-rc.2` corresponds
to the Python package version `1.0.0rc2` in wheel filenames and metadata.

For manual runs, set `create_release` to `true` to publish the verified wheels
and source distributions in a GitHub release tagged `v<project.version>`. CI
container builds are paused. See the [container guide](containers/README.md)
for local builds.

[MIT License](LICENSE) · Copyright 2026 Martin Palmer.
Modification and redistribution are permitted with the copyright and license notice retained.

## Change Log

### 1.0.0-rc.2

- Updated package identities, native Git hooks, and release automation.
- Refreshed backend compatibility and release verification.

### 1.0.0-rc.1

- Initial release candidate
