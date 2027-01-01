# Run /dev/dull from a Git hook

Copy [`.githooks`](.githooks) into a repository that already has `devdull-python`
and the desired wrappers installed, then configure Git:

```sh
git config core.hooksPath .githooks
```

On Windows, Git launches the hook through Git Bash. If `pwsh` is on `PATH`, the
launcher delegates to `.githooks/pre-commit.ps1`; otherwise, it runs the
equivalent command directly through Git's shell. The same fallback is used on
macOS and Linux.

The hook launches:

```sh
devdull-python --pre-commit
```

This selects files added, copied, modified, or renamed in the staged Git
index. If a selected file also has unstaged changes, the hook stops and lets
you stage the intended contents or set aside the unstaged edits. It passes
`--pre-commit` to registered wrappers that advertise support, so each wrapper
filters the files to the formats it owns.
Reports are written to a temporary directory and removed after the run.

All relevant wrappers run even after findings, and the hook exits non-zero for
findings or errors. Pre-commit mode suppresses full per-file diagnostic blocks
while retaining progress, coverage, timing, and result counts. Run a standalone
wrapper command when detailed diagnostics are needed.
