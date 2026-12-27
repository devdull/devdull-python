"""Render mypy findings in the shared per-file format."""

from typing import Any

from dev.dull.common.pytest import PytestActivityLabels
from dev.dull.pytest import PytestJUnitReport


class MypyJUnitReport(PytestJUnitReport):
    """Provide mypy's error codes, source context and optional hints."""

    COMMAND_NAME = "wmypy"
    TOOL_NAME = "mypy"

    @classmethod
    def activity_labels(cls) -> PytestActivityLabels:
        """Return the labels used in JUnit output."""
        return PytestActivityLabels("MypyViolation", "MypyError", "mypy tooling")

    @classmethod
    def format_failure(cls, diagnostic: dict[str, Any]) -> str:
        """Show the reported source line and any hint supplied by mypy."""
        lines = [cls.format_diagnostic(diagnostic)]
        row = diagnostic["location"]["row"]
        source = cls._source_line(diagnostic)
        if source:
            column = diagnostic["location"]["column"] - 1
            lines.append(f"{row:>4} | {source.expandtabs()}")
            lines.append(f"     | {' ' * len(source[:column].expandtabs())}^")
        if hint := diagnostic.get("help"):
            lines.append(f"help: {hint}")
        return "\n".join(lines)
