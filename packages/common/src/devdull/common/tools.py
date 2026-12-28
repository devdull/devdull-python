"""Registration contract for independently installed /dev/dull tools."""

from dataclasses import dataclass
from typing import Literal

TOOL_ENTRY_POINT_GROUP = "devdull.tools"


@dataclass(frozen=True)
class BackendSource:
    """Release metadata for a backend that is managed outside the Python environment."""

    name: str
    kind: Literal["python-index", "hashicorp", "github"]
    url: str
    constraint: str = ""


@dataclass(frozen=True)
class Tool:  # pylint: disable=too-many-instance-attributes
    """Describe a default CLI invocation and its execution requirements.

    The entry point must accept a list of arguments and return an exit code.
    Set supports_version if the entry point prints versions for --version.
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
    accepts_platform_scope: bool = False
    supports_version: bool = False
    supports_pre_commit: bool = False
    pre_commit_suffixes: tuple[str, ...] = ()
    pre_commit_excludes: tuple[str, ...] = ()
    supports_line_length: bool = False
    backend_sources: tuple[BackendSource, ...] = ()
