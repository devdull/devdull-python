"""Wbandit's concrete pytest/JUnit reporting activity."""

from typing import Any

from dev.dull.common.pytest import PytestActivityLabels
from dev.dull.pytest import PytestJUnitReport


class WbanditJUnitReport(PytestJUnitReport):
    """Apply Bandit-specific labels to shared JUnit output."""

    COMMAND_NAME = "wbandit"
    TOOL_NAME = "bandit"

    @classmethod
    def activity_labels(cls) -> PytestActivityLabels:
        return PytestActivityLabels(
            violation_type="BanditViolation",
            tool_error_type="BanditError",
            tool_error_case_name="Bandit tooling",
        )

    @classmethod
    def format_failure(cls, diagnostic: dict[str, Any]) -> str:
        """Show Bandit's source context and rule guidance when provided."""
        lines = [cls.format_diagnostic(diagnostic)]
        finding = diagnostic.get("bandit", {})
        if source := finding.get("code"):
            lines.append(source.rstrip())
        if link := finding.get("more_info"):
            lines.append(f"help: {link}")
        return "\n".join(lines)
