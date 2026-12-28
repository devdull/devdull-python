"""Discover Terraform source and run Checkov's local policies."""

# Recursive source discovery intentionally follows the same safety contract.
# pylint: disable=duplicate-code

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from devdull.common.discovery import is_project_excluded
from devdull.pytest import CommandScanResult

EXECUTABLE = "checkov"


def checkov_version() -> str | None:
    """Identify the external Checkov installation when present."""
    executable = shutil.which(EXECUTABLE)
    if executable is None:
        return None
    try:
        version = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            timeout=15,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return version or None


def tool_version() -> str:
    """Format the Checkov version for scan reports."""
    return f"checkov {checkov_version() or 'unavailable'}"


def discover(paths: list[str]) -> list[str]:
    """Collect each selected Terraform source file once."""
    files: set[str] = set()
    for argument in paths or ["."]:
        target = Path(argument).resolve()
        if target.is_dir():
            for directory, children, names in os.walk(target, onerror=_walk_error):
                if is_project_excluded(Path(directory)):
                    children[:] = []
                    continue
                children[:] = [
                    name
                    for name in children
                    if not name.startswith(".") and name != "node_modules"
                ]
                files.update(
                    str((Path(directory) / name).resolve())
                    for name in names
                    if name.endswith(".tf")
                    and (Path(directory) / name).is_file()
                    and not is_project_excluded(Path(directory) / name)
                )
        elif (
            target.is_file()
            and target.suffix == ".tf"
            and not is_project_excluded(target)
        ):
            files.add(str(target))
        else:
            raise ValueError(f"Terraform .tf file or directory not found: {argument}")
    return sorted(files)


def _walk_error(error: OSError) -> None:
    raise error


def scan(paths: list[str], checks: list[str], result: CommandScanResult) -> None:
    """Run one Checkov scan with all selected files in the same graph."""
    result.files.extend(discover(paths))
    executable = shutil.which(EXECUTABLE)
    if executable is None:
        raise FileNotFoundError(
            "Checkov was not found on PATH; install Checkov separately."
        )
    if not result.files:
        return
    # Supply an empty configuration so implicit Checkov configuration cannot
    # replace the output contract or turn on remote integrations and file writes.
    with tempfile.TemporaryDirectory(prefix="wcheckov-") as directory:
        config = Path(directory) / "checkov.yml"
        config.write_text("{}\n", encoding="utf-8")
        command = [
            executable,
            "--config-file",
            str(config),
            "--framework",
            "terraform",
            "--output",
            "json",
            "--skip-download",
            "--skip-results-upload",
            "--include-all-checkov-policies",
            "--download-external-modules",
            "false",
            *checks,
            "--file",
            *result.files,
        ]
        environment = os.environ.copy()
        environment.pop("BC_API_KEY", None)
        checked = result.run(command, env=environment, cwd=directory)
    if checked.returncode not in (0, 1):
        details = (checked.stderr or checked.stdout).strip()
        raise ValueError(
            f"Checkov exited with status {checked.returncode}. {details}".rstrip()
        )
    diagnostics = _diagnostics(checked.stdout, set(result.files))
    if checked.returncode == 1 and not diagnostics:
        raise ValueError(checked.stderr.strip() or "Checkov failed without findings.")
    result.diagnostics.extend(diagnostics)


def _diagnostics(stdout: str, files: set[str]) -> list[dict[str, Any]]:
    report = json.loads(stdout)
    if not isinstance(report, dict):
        raise TypeError("Expected a Checkov JSON report object.")
    if "results" not in report:
        # With no resources Checkov emits just its zero-count summary.
        if (
            report.get("resource_count")
            == report.get("failed")
            == report.get("parsing_errors")
            == 0
        ):
            return []
        raise ValueError("Checkov JSON report has no results.")
    results = report["results"]
    if (
        report.get("check_type") != "terraform"
        or not isinstance(results, dict)
        or not isinstance(results.get("failed_checks"), list)
        or not isinstance(results.get("parsing_errors"), list)
    ):
        raise ValueError("Invalid Checkov Terraform JSON results.")
    findings = [_finding(record, files) for record in results["failed_checks"]]
    findings.extend(
        {
            "filename": _reported_path(path, files),
            "code": "terraform-syntax",
            "message": "Checkov could not parse this Terraform file.",
            "location": {"row": None, "column": None},
        }
        for path in results["parsing_errors"]
    )
    return findings


def _finding(record: Any, files: set[str]) -> dict[str, Any]:
    if not isinstance(record, dict) or not all(
        isinstance(record.get(key), str) for key in ("check_id", "check_name")
    ):
        raise ValueError("Invalid Checkov finding.")
    line_range = record.get("file_line_range")
    row = line_range[0] if isinstance(line_range, list) and line_range else None
    return {
        **record,
        "filename": _reported_path(record.get("file_abs_path"), files),
        "code": record["check_id"],
        "message": record["check_name"],
        "location": {"row": row, "column": None},
    }


def _reported_path(path: Any, files: set[str]) -> str:
    if (
        not isinstance(path, str)
        or (resolved := str(Path(path).resolve())) not in files
    ):
        raise ValueError(
            f"Checkov reported a file outside the scan inventory: {path!r}"
        )
    return resolved
