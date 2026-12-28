"""Render TOML syntax findings with the shared reporter."""

from typing import Any

from devdull.common.pytest import PytestActivityLabels
from devdull.pytest import PytestJUnitReport


class WtomllintJUnitReport(PytestJUnitReport):
    """Use tomllint's syntax messages and available source locations."""

    COMMAND_NAME = "wtomllint"
    TOOL_NAME = "tomllint"

    @classmethod
    def activity_labels(cls) -> PytestActivityLabels:
        """Return the TOML labels used for JUnit cases."""
        return PytestActivityLabels("TomlSyntax", "TomllintError", "tomllint tooling")

    @classmethod
    def format_diagnostic(cls, diagnostic: dict[str, Any]) -> str:
        """Show a location when the backend provided one."""
        if diagnostic["location"]["row"] is None:
            return f"{diagnostic['code']}: {diagnostic['message']}"
        return super().format_diagnostic(diagnostic)

    @classmethod
    def format_failure(cls, diagnostic: dict[str, Any]) -> str:
        """Include the affected line when tomllint can identify it."""
        headline = cls.format_diagnostic(diagnostic)
        row = diagnostic["location"]["row"]
        if row is not None and (source := cls._source_line(diagnostic)):
            column = diagnostic["location"]["column"] - 1
            indent = " " * len(source[:column].expandtabs())
            return f"{headline}\n{row:>4} | {source.expandtabs()}\n     | {indent}^"
        return headline
