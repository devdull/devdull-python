"""Wruff's concrete pytest/JUnit reporting activity."""

from pathlib import Path
from typing import Any

from dev.dull.common.pytest import PytestActivityLabels
from dev.dull.pytest import PytestJUnitReport, ScanResult


class WruffJUnitReport(PytestJUnitReport):
    """Apply Wruff-specific activity labels to the shared JUnit implementation."""

    VIOLATION_TYPE = "RuffViolation"
    TOOL_ERROR_TYPE = "WruffError"
    TOOL_ERROR_CASE_NAME = "Ruff tooling"
    COMMAND_NAME = "wruff"
    TOOL_NAME = "ruff"

    @classmethod
    def activity_labels(cls) -> PytestActivityLabels:
        return PytestActivityLabels(
            violation_type=cls.VIOLATION_TYPE,
            tool_error_type=cls.TOOL_ERROR_TYPE,
            tool_error_case_name=cls.TOOL_ERROR_CASE_NAME,
        )


def write_report(output: Path, result: ScanResult, error: str | None = None) -> None:
    """Write a report using Wruff-specific JUnit labels."""
    WruffJUnitReport.write_report(output, result, error)


def group_diagnostics(
    diagnostics: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Group Ruff diagnostics by their resolved source path."""
    return WruffJUnitReport.group_diagnostics(diagnostics)


def format_diagnostic(diagnostic: dict[str, Any]) -> str:
    """Format one Ruff diagnostic for terminal output."""
    return WruffJUnitReport.format_diagnostic(diagnostic)
