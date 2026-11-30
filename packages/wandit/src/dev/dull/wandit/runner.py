"""Run Bandit and normalize its per-file JSON results."""

# Other wrappers use the same subprocess settings for text diagnostics.
# pylint: disable=duplicate-code

import json
import os
import subprocess
from importlib.metadata import version
from pathlib import Path

from bandit.cli.main import _get_options_from_ini  # type: ignore[import-untyped]
from bandit.core.constants import EXCLUDE  # type: ignore[import-untyped]

from dev.dull.common.constants import TEXT_ENCODING
from dev.dull.pytest import FileScanResult


VIRTUALENV_NAMES = (".venv*", "venv", ".env", "env")


def bandit_version() -> str:
    """Return the installed Bandit version."""
    return version("bandit")


def _exclusion_args(ini: str | None, targets: list[str]) -> list[str]:
    # Bandit gives CLI exclusions precedence over INI exclusions.
    try:
        ini_options = _get_options_from_ini(ini, targets) or {}
    except SystemExit as exc:
        raise ValueError("Bandit could not resolve its INI configuration.") from exc
    excluded = ini_options.get("exclude") or ",".join(EXCLUDE)
    patterns = [
        pattern
        for name in VIRTUALENV_NAMES
        for pattern in (f"{name}{os.sep}*", f"*{os.sep}{name}{os.sep}*")
    ]
    return ["--exclude", ",".join([excluded, *patterns])]


def scan(
    paths: list[str],
    config: str | None,
    result: FileScanResult,
    include_virtualenvs: bool = False,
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
    if not include_virtualenvs:
        arguments.extend(_exclusion_args(ini, targets))
    arguments.extend(["--", *targets])
    checked = subprocess.run(
        arguments,
        capture_output=True,
        text=True,
        encoding=TEXT_ENCODING,
        errors="replace",
        check=False,
    )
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
