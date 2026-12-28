"""Shared identity and data-contract constants for /dev/dull packages."""

from devdull.common.constants import (
    DIAGNOSTIC_CODE,
    DIAGNOSTIC_END_LOCATION,
    DIAGNOSTIC_FILENAME,
    DIAGNOSTIC_LOCATION,
    DIAGNOSTIC_MESSAGE,
    HUMAN_READABLE_NAME,
    LOCATION_COLUMN,
    LOCATION_ROW,
    MAX_LINE_LENGTH,
    ROOT_NAMESPACE,
    TEXT_ENCODING,
)
from devdull.common.discovery import PLATFORM_CONFIG_DIRS, Platform
from devdull.common.pytest import PytestActivity, PytestActivityLabels
from devdull.common.tools import TOOL_ENTRY_POINT_GROUP, Tool

__all__ = [
    "DIAGNOSTIC_CODE",
    "DIAGNOSTIC_END_LOCATION",
    "DIAGNOSTIC_FILENAME",
    "DIAGNOSTIC_LOCATION",
    "DIAGNOSTIC_MESSAGE",
    "HUMAN_READABLE_NAME",
    "LOCATION_COLUMN",
    "LOCATION_ROW",
    "MAX_LINE_LENGTH",
    "PLATFORM_CONFIG_DIRS",
    "ROOT_NAMESPACE",
    "TEXT_ENCODING",
    "TOOL_ENTRY_POINT_GROUP",
    "Platform",
    "PytestActivity",
    "PytestActivityLabels",
    "Tool",
]
