"""Wymarkdownlnt's concrete pytest/JUnit reporting activity."""

from dev.dull.common.pytest import PytestActivityLabels
from dev.dull.pytest import PytestJUnitReport


class WymarkdownlntJUnitReport(PytestJUnitReport):
    """Apply PyMarkdown-specific labels to shared JUnit output."""

    VIOLATION_TYPE = "PyMarkdownViolation"
    TOOL_ERROR_TYPE = "PyMarkdownError"
    TOOL_ERROR_CASE_NAME = "PyMarkdown tooling"
    COMMAND_NAME = "wymarkdownlnt"
    TOOL_NAME = "pymarkdownlnt"

    @classmethod
    def activity_labels(cls) -> PytestActivityLabels:
        return PytestActivityLabels(
            violation_type=cls.VIOLATION_TYPE,
            tool_error_type=cls.TOOL_ERROR_TYPE,
            tool_error_case_name=cls.TOOL_ERROR_CASE_NAME,
        )
