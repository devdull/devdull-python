"""Application defaults, Ruff options and reporting constants."""

import re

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

# Ruff execution and read-only option policy.
RUFF_CHECK_COMMAND = "check"
RUFF_OUTPUT_FILE_ENV = "RUFF_OUTPUT_FILE"
OUTPUT_FILE_OPTION = "--output-file"
OUTPUT_FORMAT_OPTION = "--output-format"
DISCOVERY_OPTION = "--show-files"
READ_ONLY_OPTIONS = ("--no-fix", "--no-fix-only")
JSON_FORMAT = "json"
FULL_FORMAT = "full"
INCOMPATIBLE_SHORT_OPTIONS = frozenset("woeh")
OUTPUT_FILE_SHORT_OPTION = "o"
DISCOVERY_LABEL = "show files"
# Wuff owns execution and reporting; Ruff owns its evolving lint option syntax.
# These modes conflict with a finite, read-only JSON scan.
INCOMPATIBLE_OPTIONS = {
    "--fix",
    "--fix-only",
    "--unsafe-fixes",
    "--add-noqa",
    "--diff",
    "--watch",
    OUTPUT_FILE_OPTION,
    OUTPUT_FORMAT_OPTION,
    "--statistics",
    DISCOVERY_OPTION,
    "--show-settings",
    "--show-fixes",
    "--exit-zero",
    "--exit-non-zero-on-fix",
    "--help",
    VERSION_OPTION,
}

# Terminal statuses, colours and Ruff guidance.
SUCCESS_STATUS = "PASSED"
FAILURE_STATUS = "FAILED"
SKIPPED_STATUS = "SKIPPED"
TERMINAL_WIDTH = 80
FAILURES_TITLE = "FAILURES"
ERRORS_TITLE = "ERRORS"
SHORT_SUMMARY_TITLE = "short test summary info"
SUCCESS_COLOUR = "\033[32m"
FAILURE_COLOUR = "\033[31m"
SKIPPED_COLOUR = "\033[33m"
RESET_COLOUR = "\033[0m"
NO_COLOUR_ENV = "NO_COLOR"
FIXABILITY_PREFIXES = ("[*] ", "No fixes available")
FIX_INFORMATION_PREFIXES = (*FIXABILITY_PREFIXES, "help:")
RUFF_DIAGNOSTICS_LABEL = (
    "Ruff diagnostics (fix suggestions apply to ruff check; Wuff is read-only):"
)
RUFF_FIX_GUIDANCE_LABEL = (
    "Ruff fix guidance (run fix options with ruff check; Wuff is read-only):"
)
RUFF_FIX_COMMAND = "ruff check --fix"
RUFF_UNSAFE_FIX_COMMAND = "ruff check --fix --unsafe-fixes"

# Session metadata.
SESSION_TITLE = "Wuff session starts"
CONFIG_OPTION = "--config"
ISOLATED_OPTION = "--isolated"
REPORT_FORMAT = "JUnit XML"

# JUnit structure and XML text handling.
JUNIT_ROOT = "testsuites"
JUNIT_SUITE = "testsuite"
JUNIT_CASE = "testcase"
JUNIT_FAILURE = "failure"
JUNIT_ERROR = "error"
JUNIT_SKIPPED = "skipped"
VIOLATION_TYPE = "RuffViolation"
TOOL_ERROR_TYPE = "WuffError"
TOOL_ERROR_CASE_NAME = "Ruff tooling"
SYNTAX_DIAGNOSTIC_LABEL = "syntax"
INCOMPLETE_SCAN_MESSAGE = "Scan incomplete due to a tooling error"
INVALID_XML_CHARACTERS = re.compile(
    r"[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]"
)
