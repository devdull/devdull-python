# Run /dev/dull from pre-commit

Copy [`.pre-commit-config.yaml`](.pre-commit-config.yaml) into a repository
that already has `devdull` and the desired wrappers installed, then run:

```sh
pre-commit install
```

The hook is a Python-based pre-commit entry that launches:

```sh
devdull precommit
```

`verbose: true` is intentional: pre-commit displays one compact result line per
linter. Each line includes the status, completed percentage, overall tool
count, and file coverage.

The repository configuration is consumed by
[pre-commit](https://pypi.org/project/pre-commit/) through `pre-commit install`
and `pre-commit run`; `/dev/dull` itself does not replace the pre-commit
runner. Git invokes the hook through Python-managed cross-platform machinery.

`devdull` selects existing files added, copied, modified, or renamed in the
latest Git commit (`HEAD`). It passes `--pre-commit` to registered wrappers that
advertise support, so each wrapper filters the files to the formats it owns.
Reports are written to a temporary directory and removed after the run.
All relevant wrappers run even after findings so the final summary includes
file coverage for every applicable tool. The hook still exits non-zero when
any wrapper reports findings or errors. Pre-commit mode suppresses the full
per-file diagnostic blocks and retains the progress bar, failure status, and
coverage, time, and warning/error counts. Run the standalone wrapper command
when detailed diagnostics are needed.

This hook is cross-platform: there is no POSIX shell script to install or edit.
Install `pre-commit` and the selected `devdull.*` distributions into the hook
environment or project environment as appropriate for the repository.

To keep installation reproducible in a uv project, install development
dependencies and use the repository-root command:

```sh
uv sync --all-packages --all-groups
uv run pre-commit install
```

The workspace and example hooks both run `devdull precommit`. Activate the
project environment before committing so the hook can find `devdull` on `PATH`.
When rebuilding a workspace wheel without a version bump, refresh the install with
`uv sync --all-packages --all-groups --no-editable --reinstall`.

The `precommit` controller checks the latest existing commit, not the Git index.
It passes wrapper-level `--pre-commit` internally. This is
useful for inspecting `HEAD` consistently, including in post-checkout CI-like
workflows. Run any desired staged-file prechecks separately before committing.

## Change Log

### 1.0.0-rc.1

- Initial release candidate
