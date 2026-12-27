"""Run Bandit and normalize its per-file JSON results."""

# Other wrappers use the same subprocess settings for text diagnostics.
# pylint: disable=duplicate-code

import json
import os
import subprocess
from collections.abc import Collection
from pathlib import Path

from bandit.cli.main import _get_options_from_ini  # type: ignore[import-untyped]
from bandit.core.constants import EXCLUDE  # type: ignore[import-untyped]

from dev.dull.common.discovery import (
    OUTPUT_DIRECTORIES,
    VIRTUALENV_PATTERNS,
    hidden_path_globs,
)
from dev.dull.common.versions import executable_version
from dev.dull.pytest import CommandScanResult, FileScanResult


def bandit_version() -> str | None:
    """Return the version of the executable used for scans."""
    return executable_version("bandit")


def _exclusion_args(
    ini: str | None,
    targets: list[str],
    include_virtualenvs: bool,
    folders: Collection[str],
) -> list[str]:
    # Bandit gives CLI exclusions precedence over INI exclusions.
    try:
        ini_options = _get_options_from_ini(ini, targets) or {}
    except SystemExit as exc:
        raise ValueError("Bandit could not resolve its INI configuration.") from exc
    # Bandit also checks exclusions as substrings. Its bare .git default
    # would match .github, so use the path-scoped hidden rules below.
    excluded = ini_options.get("exclude") or ",".join(
        name for name in EXCLUDE if name != ".git"
    )
    names = (
        OUTPUT_DIRECTORIES
        if include_virtualenvs
        else OUTPUT_DIRECTORIES + VIRTUALENV_PATTERNS
    )
    patterns: list[str] = []
    hidden, hidden_prefixes = hidden_path_globs(
        os.sep, folders, include_virtualenvs=include_virtualenvs
    )
    for target in targets:
        if Path(target).is_dir():
            # Bandit keeps the spelling of the recursive root in discovered paths.
            patterns.extend(
                pattern
                for name in names
                for pattern in (
                    os.path.join(target, name, "*"),
                    os.path.join(target, "*", name, "*"),
                )
            )
            for root in (target, os.path.join(target, "*")):
                patterns.extend(os.path.join(root, name) for name in hidden)
                patterns.extend(
                    os.path.join(root, name, "*") for name in hidden_prefixes
                )
    return ["--exclude", ",".join([excluded, *patterns])]


def scan(
    paths: list[str],
    config: str | None,
    result: CommandScanResult,
    include_virtualenvs: bool,
    folders: Collection[str],
) -> None:
    """Run Bandit recursively and collect every analyzed Python file."""
    arguments = ["bandit", "-r", "-f", "json", "-q"]
    ini = None
    if config:
        if not Path(config).is_file():
            raise FileNotFoundError(f"Bandit configuration not found: {config}")
        option = (
            "--ini"
            if Path(config).suffix.lower() in (".ini", ".cfg")
            or Path(config).name == ".bandit"
            else "-c"
        )
        arguments.extend([option, config])
        if option == "--ini":
            ini = config
    targets = paths or ["."]
    arguments.extend(_exclusion_args(ini, targets, include_virtualenvs, folders))
    arguments.extend(["--", *targets])
    checked = result.run(arguments)
    _collect_report(checked, result)


def _collect_report(
    checked: subprocess.CompletedProcess[str], result: FileScanResult
) -> None:
    if checked.returncode not in (0, 1):
        raise subprocess.CalledProcessError(
            checked.returncode,
            checked.args,
            output=checked.stdout,
            stderr=checked.stderr,
        )
    if not checked.stdout.strip():
        raise ValueError(f"Bandit returned no JSON report: {checked.stderr.strip()}")
    try:
        report = json.loads(checked.stdout)
        metrics = report["metrics"]
        findings = report["results"]
        errors = report["errors"]
        if (
            not isinstance(metrics, dict)
            or not isinstance(findings, list)
            or not isinstance(errors, list)
        ):
            raise ValueError("unexpected report structure")
        result.files.extend(
            str(Path(filename).resolve())
            for filename in metrics
            if filename != "_totals"
        )
        for finding in findings:
            result.diagnostics.append(
                {
                    "bandit": finding,
                    "filename": str(Path(finding["filename"]).resolve()),
                    "code": finding["test_id"],
                    "message": f"{finding['issue_severity']}: {finding['issue_text']}",
                    "location": {
                        "row": finding["line_number"],
                        "column": finding.get("col_offset", 0) + 1,
                    },
                }
            )
        for error in errors:
            result.files.append(str(Path(error["filename"]).resolve()))
        if errors:
            raise ValueError(
                "Bandit could not scan: "
                + "; ".join(
                    f"{error['filename']}: {error['reason']}" for error in errors
                )
            )
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid Bandit JSON report: {exc}") from exc
    if checked.returncode == 1 and not result.diagnostics:
        raise ValueError("Bandit reported failure without diagnostics.")
