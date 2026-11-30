"""Run PySentry and normalize a project audit into a JUnit result."""

# Other wrappers use the same subprocess settings for text diagnostics.
# pylint: disable=duplicate-code

import json
import subprocess
import tempfile
from importlib.metadata import version
from pathlib import Path
from typing import Any

from dev.dull.common.constants import TEXT_ENCODING
from dev.dull.pytest import FileScanResult


def pysentry_version() -> str:
    """Return the installed PySentry distribution version."""
    return version("pysentry-rs")


def scan(project: str, config: str | None, result: FileScanResult) -> None:
    """Audit one project while retaining PySentry's configured failure policy."""
    # pylint: disable=too-many-branches
    directory = Path(project).resolve()
    if not directory.is_dir():
        raise ValueError(f"PySentry project directory not found: {project}")
    if config and not Path(config).is_file():
        raise FileNotFoundError(f"PySentry configuration not found: {config}")
    result.files.append(str(directory))
    with tempfile.TemporaryDirectory(prefix="wysentry-") as temp_dir:
        output = Path(temp_dir) / "audit.json"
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
        arguments.extend(["--", str(directory)])
        checked = subprocess.run(
            arguments,
            capture_output=True,
            text=True,
            encoding=TEXT_ENCODING,
            errors="replace",
            check=False,
        )
        if checked.returncode not in (0, 1):
            details = checked.stderr.strip() or checked.stdout.strip()
            if output.is_file():
                details = (
                    f"{details}\n{output.read_text(encoding=TEXT_ENCODING)}".strip()
                )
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
        print("PySentry audit details:")
        print(json.dumps(report, ensure_ascii=True, indent=2))
    if checked.returncode == 1:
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
