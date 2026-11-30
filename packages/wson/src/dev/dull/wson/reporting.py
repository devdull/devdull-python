"""Wson's concrete pytest/JUnit reporting activity."""

from dev.dull.common.pytest import PytestActivityLabels
from dev.dull.pytest import PytestJUnitReport


class WsonJUnitReport(PytestJUnitReport):
    """Apply JSON-specific labels to shared JUnit output."""

    VIOLATION_TYPE = "JsonViolation"
    TOOL_ERROR_TYPE = "JsonError"
    TOOL_ERROR_CASE_NAME = "JSON tooling"
    COMMAND_NAME = "wson"
    TOOL_NAME = "json"

    @classmethod
    def activity_labels(cls) -> PytestActivityLabels:
        return PytestActivityLabels(
            violation_type=cls.VIOLATION_TYPE,
            tool_error_type=cls.TOOL_ERROR_TYPE,
            tool_error_case_name=cls.TOOL_ERROR_CASE_NAME,
        )
