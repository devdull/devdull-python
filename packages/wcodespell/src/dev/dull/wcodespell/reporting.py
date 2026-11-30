"""Wcodespell's concrete pytest/JUnit reporting activity."""

from dev.dull.common.pytest import PytestActivityLabels
from dev.dull.pytest import PytestJUnitReport


class WcodespellJUnitReport(PytestJUnitReport):
    """Apply codespell-specific labels to shared JUnit output."""

    COMMAND_NAME = "wcodespell"
    TOOL_NAME = "codespell"

    @classmethod
    def activity_labels(cls) -> PytestActivityLabels:
        return PytestActivityLabels(
            violation_type="CodespellViolation",
            tool_error_type="CodespellError",
            tool_error_case_name="codespell tooling",
        )
