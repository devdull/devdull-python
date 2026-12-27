"""Render Pylint findings as per-file terminal and JUnit results."""

from collections import Counter
from typing import Any

from dev.dull.common.pytest import PytestActivityLabels
from dev.dull.pytest import PytestJUnitReport


class PylintJUnitReport(PytestJUnitReport):
    """Provide Pylint labels, source context and rule guidance."""

    COMMAND_NAME = "wpylint"
    TOOL_NAME = "pylint"

    @classmethod
    def activity_labels(cls) -> PytestActivityLabels:
        """Return the labels used in JUnit output."""
        return PytestActivityLabels("PylintViolation", "PylintError", "Pylint tooling")

    @classmethod
    def format_failure(cls, diagnostic: dict[str, Any]) -> str:
        """Show the reported source line and Pylint's rule description."""
        lines = [cls.format_diagnostic(diagnostic)]
        row = diagnostic["location"]["row"]
        source = cls._source_line(diagnostic)
        if source:
            lines.append(f"{row:>4} | {source.expandtabs()}")
            message = diagnostic.get("pylint", {})
            if message.get("endLine") == row or diagnostic["code"] == "E0001":
                start = min(len(source), diagnostic["location"]["column"] - 1)
                end = min(len(source), message.get("endColumn") or start + 1)
                left = len(source[:start].expandtabs())
                width = max(1, len(source[:end].expandtabs()) - left)
                lines.append(f"     | {' ' * left}{'^' * width}")
        if help_text := diagnostic.get("help"):
            lines.append(f"help: {help_text}")
        return "\n".join(lines)

    @classmethod
    def format_short_diagnostic(cls, diagnostic: dict[str, Any]) -> str:
        """Keep multiline diagnostic bodies in the detailed section and JUnit."""
        headline = diagnostic["message"].partition("\n")[0]
        return cls.format_diagnostic({**diagnostic, "message": headline})


def print_rule_totals(diagnostics: list[dict[str, Any]]) -> None:
    """Show frequent checks first so repeated findings are easy to triage."""
    counts = Counter(
        (item["code"], item.get("pylint", {}).get("symbol", "")) for item in diagnostics
    )
    print("Pylint findings by rule")
    for (code, symbol), count in sorted(
        counts.items(), key=lambda entry: (-entry[1], entry[0])
    ):
        label = f"{code} {symbol}".rstrip()
        print(f"  {count:>4}  {label}")
