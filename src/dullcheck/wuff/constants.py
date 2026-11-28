"""Shared application defaults and Ruff diagnostic field names."""

DISTRIBUTION_NAME = "dullcheck.wuff"
COMMAND_NAME = "wuff"
RUFF_EXECUTABLE = "ruff"
DEFAULT_REPORT = "TEST-ruff.xml"
REPORT_SUFFIX = ".xml"
ARGUMENT_SEPARATOR = "--"
TEXT_ENCODING = "utf-8"
VERSION_OPTION = "--version"
VERSION_TIMEOUT_SECONDS = 5

DIAGNOSTIC_FILENAME = "filename"
DIAGNOSTIC_MESSAGE = "message"
DIAGNOSTIC_CODE = "code"
DIAGNOSTIC_LOCATION = "location"
DIAGNOSTIC_END_LOCATION = "end_location"
LOCATION_ROW = "row"
LOCATION_COLUMN = "column"
