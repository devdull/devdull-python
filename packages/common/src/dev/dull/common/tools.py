"""Registration contract for independently installed /dev/dull tools."""

from dataclasses import dataclass

TOOL_ENTRY_POINT_GROUP = "dev.dull.tools"


@dataclass(frozen=True)
class Tool:
    """Describe a default CLI invocation and its execution requirements.

    The entry point must accept a list of arguments and return an exit code.
    Discovery imports this descriptor, so providers should avoid running scans
    or importing their CLI when defining it.
    """

    name: str
    description: str
    entry_point: str
    required_distributions: tuple[str, ...] = ()
    required_executables: tuple[str, ...] = ()
    report_filename: str | None = None
    report_option: str = "-o"
