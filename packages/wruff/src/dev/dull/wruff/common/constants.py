"""Constants used across the Wruff namespace."""

from dev.dull.common.constants import ROOT_NAMESPACE

WRUFF_DISTRIBUTION_NAME = f"{ROOT_NAMESPACE}.wruff"
COMMAND_NAME = "wruff"
RUFF_EXECUTABLE = "ruff"
DEFAULT_REPORT = "TEST-wruff.xml"
REPORT_SUFFIX = ".xml"
ARGUMENT_SEPARATOR = "--"
VERSION_OPTION = "--version"
VERSION_TIMEOUT_SECONDS = 5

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
# Wruff owns execution and reporting; Ruff owns its evolving lint option syntax.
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
SHORT_SUMMARY_TITLE = f"short test summary info [{RUFF_EXECUTABLE}]"
SUCCESS_COLOUR = "\033[32m"
FAILURE_COLOUR = "\033[31m"
SKIPPED_COLOUR = "\033[33m"
RESET_COLOUR = "\033[0m"
NO_COLOUR_ENV = "NO_COLOR"
FIXABILITY_PREFIXES = ("[*] ", "No fixes available")
FIX_INFORMATION_PREFIXES = (*FIXABILITY_PREFIXES, "help:")
RUFF_DIAGNOSTICS_LABEL = (
    "Ruff diagnostics (fix suggestions apply to ruff check; Wruff is read-only):"
)
RUFF_FIX_GUIDANCE_LABEL = (
    "Ruff fix guidance (run fix options with ruff check; Wruff is read-only):"
)
RUFF_FIX_COMMAND = "ruff check --fix"
RUFF_UNSAFE_FIX_COMMAND = "ruff check --fix --unsafe-fixes"

# Session metadata.
SESSION_TITLE = "Wruff session starts"
CONFIG_OPTION = "--config"
ISOLATED_OPTION = "--isolated"
REPORT_FORMAT = "JUnit XML"
