"""Wruff's concrete pytest/JUnit reporting activity."""

from devdull.common.pytest import PytestActivityLabels
from devdull.pytest import PytestJUnitReport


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
