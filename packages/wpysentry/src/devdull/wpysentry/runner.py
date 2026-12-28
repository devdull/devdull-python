"""Run PySentry and normalize a project audit into a JUnit result."""

# Other wrappers use the same subprocess settings for text diagnostics.
# pylint: disable=duplicate-code

import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from devdull.common.constants import TEXT_ENCODING
from devdull.common.versions import executable_version
from devdull.pytest import CommandScanResult
from devdull.wpysentry.workspace import (
    project_directories,
    resolve_workspace_selection,
    workspace_projects,
)
from tomlkit import dumps


def pysentry_version() -> str | None:
    """Return the version of the executable used for scans."""
    return executable_version("pysentry-rs", label="pysentry")


def scan(project: str, config: str | None, result: CommandScanResult) -> None:
    """Audit each discovered project independently using the configured policy."""
    directory = Path(project).resolve()
    if not directory.is_dir():
        raise ValueError(f"PySentry project directory not found: {project}")
    if config and not Path(config).is_file():
        raise FileNotFoundError(f"PySentry configuration not found: {config}")
    selection = resolve_workspace_selection(directory)
    projects = (
        [selection.project]
        if selection.root != selection.project
        else project_directories(selection.root)
    )
    scopes = workspace_projects(selection.root)
    result.files.extend(map(str, projects))
    locks = {scope.directory: scope.lock for scope in scopes}
    errors = []
    with tempfile.TemporaryDirectory(prefix="wpysentry-") as temp_dir:
        for index, target in enumerate(projects):
            try:
                scratch = Path(temp_dir) / str(index)
                scratch.mkdir()
                if target in locks:
                    shutil.copyfile(
                        target / "pyproject.toml", scratch / "pyproject.toml"
                    )
                    (scratch / "uv.lock").write_text(
                        dumps(locks[target]), encoding=TEXT_ENCODING
                    )
                _scan_project(target, scratch, config, result, scoped=target in locks)
                result.completed_files.add(str(target))
            except (OSError, ValueError) as exc:
                errors.append(f"{target}: {exc}")
    if errors:
        raise ValueError("\n".join(errors))


def _scan_project(
    directory: Path,
    scratch: Path,
    config: str | None,
    result: CommandScanResult,
    *,
    scoped: bool,
) -> None:
    output = scratch / "audit.json"
    arguments = [
        "pysentry-rs",
        "--format",
        "json",
        "--output",
        str(output),
        "--no-ci-detect",
        "--quiet",
    ]
    if config:
        arguments.extend(["--config", str(Path(config).resolve())])
    arguments.extend(["--", str(scratch if scoped else directory)])
    checked = result.run(arguments, cwd=directory)
    if checked.returncode not in (0, 1):
        details = checked.stderr.strip() or checked.stdout.strip()
        if output.is_file():
            details = f"{details}\n{output.read_text(encoding=TEXT_ENCODING)}".strip()
        raise ValueError(
            f"PySentry audit incomplete (exit {checked.returncode}): {details}"
        )
    if not output.is_file():
        raise ValueError(
            f"PySentry did not produce an audit report: {checked.stderr.strip()}"
        )
    try:
        report: Any = json.loads(output.read_text(encoding=TEXT_ENCODING))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid PySentry JSON report: {exc}") from exc
    _record_project(directory, report, checked.returncode, result)


def _record_project(
    directory: Path, report: Any, status: int, result: CommandScanResult
) -> None:
    if not isinstance(report, dict) or not all(
        isinstance(report.get(key), expected)
        for key, expected in (
            ("vulnerabilities", list),
            ("maintenance_issues", list),
            ("partial", bool),
            ("failed_sources", list),
            ("warnings", list),
        )
    ):
        raise ValueError("Invalid PySentry JSON report structure.")
    if report["partial"]:
        raise ValueError(
            f"PySentry audit incomplete: {json.dumps(report, ensure_ascii=True)}"
        )
    for warning in report["warnings"]:
        result.warnings.append(
            _audit_warning(
                directory, "PySentryWarning", f"PySentry warning: {warning}", report
            )
        )
    if report["vulnerabilities"] or report["maintenance_issues"]:
        print(f"PySentry audit details: {directory}")
        print(json.dumps(report, ensure_ascii=True, indent=2))
    if status == 1:
        result.diagnostics.append(
            {
                "filename": str(directory),
                "code": "PySentry",
                "message": (
                    f"Audit failed: {len(report['vulnerabilities'])} vulnerabilities, "
                    f"{len(report['maintenance_issues'])} maintenance issues"
                ),
                "location": {"row": 1, "column": 1},
                "audit": report,
            }
        )
    elif report["vulnerabilities"] or report["maintenance_issues"]:
        message = (
            "PySentry reported findings below the configured failure threshold: "
            f"{len(report['vulnerabilities'])} vulnerabilities, "
            f"{len(report['maintenance_issues'])} maintenance issues."
        )
        result.warnings.append(
            _audit_warning(directory, "PySentryThreshold", message, report)
        )


def _audit_warning(
    directory: Path, code: str, message: str, report: dict[str, Any]
) -> dict[str, Any]:
    return {
        "filename": str(directory),
        "code": code,
        "message": message,
        "location": {"row": 1, "column": 1},
        "severity": "warning",
        "audit": report,
    }
