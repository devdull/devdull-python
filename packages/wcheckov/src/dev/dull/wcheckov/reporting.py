"""Render Wcheckov results using the shared pytest-style reporter."""

from typing import Any

from dev.dull.common.pytest import PytestActivityLabels
from dev.dull.pytest import PytestJUnitReport


class WcheckovJUnitReport(PytestJUnitReport):
    """Apply Checkov labels and include source and remediation in failures."""

    COMMAND_NAME = "wcheckov"
    TOOL_NAME = "checkov"

    @classmethod
    def activity_labels(cls) -> PytestActivityLabels:
        """Return the JUnit labels for Checkov results."""
        return PytestActivityLabels(
            violation_type="CheckovViolation",
            tool_error_type="CheckovError",
            tool_error_case_name="Checkov tooling",
        )

    @classmethod
    def format_diagnostic(cls, diagnostic: dict[str, Any]) -> str:
        """Show the source line when Checkov supplies one."""
        message = f"{diagnostic['code']}: {diagnostic['message']}"
        row = diagnostic["location"]["row"]
        return f"{message} (line {row})" if row else message

    @classmethod
    def format_failure(cls, diagnostic: dict[str, Any]) -> str:
        """Include the backend source excerpt and remediation link."""
        lines = [cls.format_diagnostic(diagnostic)]
        for number, source in diagnostic.get("code_block") or []:
            lines.append(f"{number:>4} | {source.rstrip()}")
        if guideline := diagnostic.get("guideline"):
            lines.append(f"help: {guideline}")
        return "\n".join(lines)
