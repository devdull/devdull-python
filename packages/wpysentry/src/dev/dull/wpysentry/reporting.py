"""Wpysentry's concrete pytest/JUnit reporting activity."""

from dev.dull.common.pytest import PytestActivityLabels
from dev.dull.pytest import PytestJUnitReport


class WpysentryJUnitReport(PytestJUnitReport):
    """Apply PySentry-specific labels to shared JUnit output."""

    COMMAND_NAME = "wpysentry"
    TOOL_NAME = "pysentry-rs"

    @classmethod
    def activity_labels(cls) -> PytestActivityLabels:
        return PytestActivityLabels(
            violation_type="PySentryViolation",
            tool_error_type="PySentryError",
            tool_error_case_name="PySentry tooling",
        )
