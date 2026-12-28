"""Apply Wlineend-specific labels to shared terminal and JUnit reporting."""

from devdull.common.pytest import PytestActivityLabels
from devdull.pytest import PytestJUnitReport


class LineendJUnitReport(PytestJUnitReport):
    """Render one testcase per discovered text file."""

    COMMAND_NAME = "wlineend"
    TOOL_NAME = "lineend"

    @classmethod
    def activity_labels(cls) -> PytestActivityLabels:
        """Return labels used for findings and tooling errors."""
        return PytestActivityLabels(
            violation_type="MissingFinalNewline",
            tool_error_type="LineendError",
            tool_error_case_name="lineend tooling",
        )
