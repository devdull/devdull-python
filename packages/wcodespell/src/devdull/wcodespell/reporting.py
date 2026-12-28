"""Wcodespell's concrete pytest/JUnit reporting activity."""

from typing import Any

from devdull.common.pytest import PytestActivityLabels
from devdull.pytest import PytestJUnitReport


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

    @classmethod
    def format_diagnostic(cls, diagnostic: dict[str, Any]) -> str:
        """Keep location at line level when Codespell's output is ambiguous."""
        location = diagnostic["location"]
        if location["column"] is None:
            return (
                f"{diagnostic['code']}: {diagnostic['message']} "
                f"(line {location['row']})"
            )
        return super().format_diagnostic(diagnostic)

    @classmethod
    def format_failure(cls, diagnostic: dict[str, Any]) -> str:
        """Show the native replacement and underline a uniquely identified word."""
        lines = [cls.format_diagnostic(diagnostic)]
        if source := diagnostic.get("source"):
            location = diagnostic["location"]
            lines.append(f"{location['row']:>4} | {source.expandtabs()}")
            if column := location["column"]:
                left = len(source[: column - 1].expandtabs())
                lines.append(f"     | {' ' * left}{'^' * len(diagnostic['word'])}")
        return "\n".join(lines)
