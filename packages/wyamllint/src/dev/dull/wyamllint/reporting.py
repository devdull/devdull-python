"""Wyamllint's concrete pytest/JUnit reporting activity."""

from dev.dull.common.pytest import PytestActivityLabels
from dev.dull.pytest import PytestJUnitReport


class WyamllintJUnitReport(PytestJUnitReport):
    """Apply yamllint-specific labels to shared JUnit output."""

    VIOLATION_TYPE = "YamlLintViolation"
    TOOL_ERROR_TYPE = "YamlLintError"
    TOOL_ERROR_CASE_NAME = "yamllint tooling"
    COMMAND_NAME = "wyamllint"
    TOOL_NAME = "yamllint"

    @classmethod
    def activity_labels(cls) -> PytestActivityLabels:
        return PytestActivityLabels(
            violation_type=cls.VIOLATION_TYPE,
            tool_error_type=cls.TOOL_ERROR_TYPE,
            tool_error_case_name=cls.TOOL_ERROR_CASE_NAME,
        )
