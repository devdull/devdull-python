"""Shared contracts for tool-specific pytest reporting activities."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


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
