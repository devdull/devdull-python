"""Shared contracts for tool-specific pytest reporting activities."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum


class FileOutcome(StrEnum):
    """Outcome of a discovered file or project in a scan report."""

    PASSED = "PASSED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"

    @classmethod
    def from_scan(cls, *, has_findings: bool, incomplete: bool) -> "FileOutcome":
        """Keep findings visible even when the backend did not finish."""
        if has_findings:
            return cls.FAILED
        return cls.SKIPPED if incomplete else cls.PASSED


class ScanPhase(StrEnum):
    """Standard labels for operations reported by the built-in wrappers."""

    CHECK = "check"
    DISCOVER = "discover"
    DISCOVERY = "discovery"
    FORMAT = "format"
    FULL = "full"
    JSON = "json"
    LINT = "lint"
    SHOW_FILES = "show files"
    TYPE_CHECK = "type check"
    VALIDATION = "validation"


@dataclass(frozen=True)
class PytestActivityLabels:
    """JUnit labels supplied by a concrete calling tool."""

    violation_type: str
    tool_error_type: str
    tool_error_case_name: str


class PytestActivity(ABC):  # pylint: disable=too-few-public-methods
    """Abstract identity required by a concrete pytest-reporting tool."""

    @classmethod
    @abstractmethod
    def activity_labels(cls) -> PytestActivityLabels:
        """Return tool-specific labels for lint failures and tool errors."""
