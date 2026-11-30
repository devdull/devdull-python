# `dev.dull.wandit`

`wandit` wraps Bandit with per-file pytest-style results and JUnit XML.

```sh
wandit .
wandit --config bandit.yaml src/
wandit --config pyproject.toml src/
wandit -o reports/TEST-security.xml src/
wandit --include-virtualenvs .
wandit --version
```

The default report is `TEST-wandit.xml`. Bandit INI, YAML and TOML
configuration files are supported. Scans are read-only; any Bandit finding
marks its source file as failed. Files Bandit cannot analyze are reported as
skipped alongside a tooling error rather than as passes.
Directories named `.venv*`, `venv`, `.env`, or `env` are excluded by default;
use `--include-virtualenvs` to include them.

The minimum supported Bandit version is 1.9.1. Earlier releases tested did not
reliably scan on Python 3.14.

## Optional orchestration

Run this wrapper with its defaults alongside other installed tools using
`dull run wandit`. See the [controller guide](../dull/README.md) for
discovery, tool selection and execution.
