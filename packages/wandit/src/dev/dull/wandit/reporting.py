"""Wandit's concrete pytest/JUnit reporting activity."""

from dev.dull.common.pytest import PytestActivityLabels
from dev.dull.pytest import PytestJUnitReport


class WanditJUnitReport(PytestJUnitReport):
    """Apply Bandit-specific labels to shared JUnit output."""

    COMMAND_NAME = "wandit"
    TOOL_NAME = "bandit"

    @classmethod
    def activity_labels(cls) -> PytestActivityLabels:
        return PytestActivityLabels(
            violation_type="BanditViolation",
            tool_error_type="BanditError",
            tool_error_case_name="Bandit tooling",
        )
