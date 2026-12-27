"""Wterraform's concrete pytest/JUnit reporting activity."""

from dev.dull.common.pytest import PytestActivityLabels
from dev.dull.pytest import PytestJUnitReport


class WterraformJUnitReport(PytestJUnitReport):
    """Apply Terraform-specific labels to shared JUnit output."""

    VIOLATION_TYPE = "TerraformViolation"
    TOOL_ERROR_TYPE = "TerraformError"
    TOOL_ERROR_CASE_NAME = "Terraform tooling"
    COMMAND_NAME = "wterraform"
    TOOL_NAME = "terraform + tflint"

    @classmethod
    def activity_labels(cls) -> PytestActivityLabels:
        return PytestActivityLabels(
            violation_type=cls.VIOLATION_TYPE,
            tool_error_type=cls.TOOL_ERROR_TYPE,
            tool_error_case_name=cls.TOOL_ERROR_CASE_NAME,
        )
