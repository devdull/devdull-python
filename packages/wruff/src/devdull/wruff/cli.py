"""Standard-library command-line front end for Wruff."""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from devdull.common.constants import DIAGNOSTIC_FILENAME
from devdull.common.discovery import add_platform_argument, resolve_platform_scan
from devdull.common.errors import subprocess_error_message
from devdull.common.line_length import add_line_length_argument, toml_has_line_length
from devdull.common.precommit import add_precommit_argument, resolve_tool_paths
from devdull.common.pytest import FileOutcome
from devdull.common.versions import print_version
from devdull.wruff import __version__
from devdull.wruff.common.constants import (
    ARGUMENT_SEPARATOR,
    COMMAND_NAME,
    DEFAULT_REPORT,
    ERRORS_TITLE,
    FAILURE_COLOUR,
    FAILURES_TITLE,
    FIX_INFORMATION_PREFIXES,
    FIXABILITY_PREFIXES,
    NO_COLOUR_ENV,
    REPORT_SUFFIX,
    RESET_COLOUR,
    RUFF_DIAGNOSTICS_LABEL,
    RUFF_FIX_COMMAND,
    RUFF_FIX_GUIDANCE_LABEL,
    RUFF_UNSAFE_FIX_COMMAND,
    SHORT_SUMMARY_TITLE,
    SKIPPED_COLOUR,
    SUCCESS_COLOUR,
    TERMINAL_WIDTH,
    VERSION_OPTION,
)
from devdull.wruff.plugin import tool
from devdull.wruff.reporting import WruffJUnitReport
from devdull.wruff.runner import Scan, ruff_version, scan
from devdull.wruff.session import print_discovery, print_start


def main(argv: list[str] | None = None) -> int:
    """Parse Wruff options, forward Ruff arguments and return the process status."""
    argv = list(sys.argv[1:] if argv is None else argv)
    boundary = (
        argv.index(ARGUMENT_SEPARATOR) if ARGUMENT_SEPARATOR in argv else len(argv)
    )
    parser = argparse.ArgumentParser(
        description=(
            "Inspect code read-only and report Ruff diagnostics per file as JUnit. "
            "Users make source changes. Paths and Ruff options are forwarded "
            "unchanged; the default path is the current directory."
        ),
        usage="%(prog)s [-o OUTPUT] [--version] [-h] [RUFF_ARGUMENTS ...]",
        allow_abbrev=False,
    )
    parser.add_argument(
        "-o", "--output", default=DEFAULT_REPORT, help="Destination JUnit report."
    )
    parser.add_argument(
        VERSION_OPTION,
        action="store_true",
        help="Show Wruff and available Ruff versions.",
    )
    add_precommit_argument(parser)
    add_line_length_argument(parser)
    add_platform_argument(parser)
    try:
        args, extra_args = parser.parse_known_args(argv[:boundary])
    except SystemExit as exc:
        if exc.code == 0:
            return 0
        # Parsing failed before a reliable output path could be determined.
        _publish(
            Path(DEFAULT_REPORT),
            Scan(),
            "Invalid Wruff arguments; see command-line usage.",
        )
        return 2
    if args.version:
        installed = ruff_version()
        return print_version(
            COMMAND_NAME,
            __version__,
            {"ruff": installed.removeprefix("ruff ") if installed else None},
        )
    return _run(args, [*extra_args, *argv[boundary + 1 :]])


def _run(args: argparse.Namespace, options: list[str]) -> int:
    """Scan once, then publish the complete or partial result."""
    started = time.perf_counter()
    result = Scan()
    error = None
    output = Path(args.output)
    try:
        if output.resolve().suffix.lower() != REPORT_SUFFIX:
            output = Path(DEFAULT_REPORT)
            raise ValueError(
                f"The report destination must be an {REPORT_SUFFIX} file; "
                f"wrote the error to {DEFAULT_REPORT}."
            )
        scope = resolve_platform_scan(args.platform)
        args.paths = []
        paths = resolve_tool_paths(args, tool)
        if args.pre_commit and not paths:
            return 0
        configured = (
            any(option.startswith("--config") for option in options)
            or toml_has_line_length(Path("pyproject.toml"), ("tool", "ruff"))
            or any(option.startswith("--line-length") for option in options)
        )
        if not configured:
            options = [f"--line-length={args.line_length}", *options]
        print_start(options, output)
        print(f"platform config: {scope.platform}", flush=True)
        scan(paths, options, result, scope.folders)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        error = _failure_message(exc)
    if not _publish(output, result, error):
        return 2
    print_discovery(result)
    if error:
        print(f"{COMMAND_NAME}: {error}", file=sys.stderr)
    _print_summary(result, output, time.perf_counter() - started, error=error)
    return 2 if error else int(bool(result.diagnostics))


def _print_summary(
    result: Scan, output: Path, elapsed: float = 0.0, error: str | None = None
) -> None:
    grouped = WruffJUnitReport.group_diagnostics(result.diagnostics)
    files = sorted(set(result.files) | set(grouped))
    use_colour = sys.stdout.isatty() and NO_COLOUR_ENV not in os.environ
    for index, filename in enumerate(files, start=1):
        status = _file_status(grouped[filename], error, use_colour)
        print(f"{filename} {status} [{index * 100 // len(files):3d}%]")
    failed = {filename: grouped[filename] for filename in files if grouped[filename]}
    if failed:
        _print_failures(failed, use_colour, result.console_output)
    _print_errors(error, use_colour)
    print(f" generated JUnit XML file: {output.resolve()} ".center(TERMINAL_WIDTH, "-"))
    _print_totals(result, elapsed, use_colour, error=bool(error))
    _print_fixability_summary(result.console_output, use_colour)


def _file_status(
    violations: list[dict[str, Any]], error: str | None, use_colour: bool
) -> str:
    outcome = FileOutcome.from_scan(
        has_findings=bool(violations), incomplete=bool(error)
    )
    if outcome is FileOutcome.SKIPPED and use_colour:
        return f"{SKIPPED_COLOUR}{outcome}{RESET_COLOUR}"
    return _styled(outcome, outcome is FileOutcome.FAILED, use_colour)


def _print_errors(error: str | None, use_colour: bool) -> None:
    if error:
        print("\n" + f" {ERRORS_TITLE} ".center(TERMINAL_WIDTH, "="))
        print(_styled(f"{COMMAND_NAME}: {error}", True, use_colour))


def _print_fixability_summary(console_output: str, use_colour: bool) -> None:
    """Repeat Ruff's own fixability guidance beneath the session totals."""
    lines = [
        _fix_commands(line)
        for line in console_output.splitlines()
        if line.startswith(FIXABILITY_PREFIXES)
    ]
    if lines:
        print(_styled("\n".join([RUFF_FIX_GUIDANCE_LABEL, *lines]), False, use_colour))


def _styled(text: str, failed: bool, use_colour: bool) -> str:
    if not use_colour:
        return text
    colour = FAILURE_COLOUR if failed else SUCCESS_COLOUR
    return f"{colour}{text}{RESET_COLOUR}"


def _print_failures(
    failed: dict[str, list[dict[str, Any]]], use_colour: bool, console_output: str
) -> None:
    print("\n" + f" {FAILURES_TITLE} ".center(TERMINAL_WIDTH, "="))
    if console_output:
        print(RUFF_DIAGNOSTICS_LABEL)
        _print_ruff_output(console_output, use_colour)
    else:
        _print_diagnostic_messages(failed)
    print("\n" + f" {SHORT_SUMMARY_TITLE} ".center(TERMINAL_WIDTH, "="))
    for filename, violations in failed.items():
        status = _styled(FileOutcome.FAILED, True, use_colour)
        print(f"{status} {filename}")
        for diagnostic in violations:
            print(f"  {WruffJUnitReport.format_diagnostic(diagnostic)}")


def _print_ruff_output(console_output: str, use_colour: bool) -> None:
    """Highlight fix information without changing Ruff's diagnostic content."""
    for line in console_output.splitlines():
        if line.startswith(FIX_INFORMATION_PREFIXES):
            line = _styled(_fix_commands(line), False, use_colour)
        print(line)


def _fix_commands(text: str) -> str:
    """Make Ruff's suggested operations explicit, runnable Ruff commands."""
    return (
        text.replace(
            "`--fix --unsafe-fixes`", f"`{RUFF_UNSAFE_FIX_COMMAND}`"
        )
        .replace("`--fix`", f"`{RUFF_FIX_COMMAND}`")
        .replace("`--unsafe-fixes`", f"`{RUFF_UNSAFE_FIX_COMMAND}`")
    )


def _print_diagnostic_messages(failed: dict[str, list[dict[str, Any]]]) -> None:
    """Retain readable diagnostics if no native rendering is available."""
    for filename, violations in failed.items():
        print(f" {filename} ".center(TERMINAL_WIDTH, "_"))
        for diagnostic in violations:
            print(f"  {WruffJUnitReport.format_diagnostic(diagnostic)}")


def _print_totals(
    result: Scan, elapsed: float, use_colour: bool, *, error: bool = False
) -> None:
    grouped = WruffJUnitReport.group_diagnostics(result.diagnostics)
    total = len(set(result.files) | set(grouped))
    failed = len(grouped)
    diagnostics = len(result.diagnostics)
    incomplete = total - failed if error else 0
    outcomes = [
        f"{count} {label}"
        for count, label in (
            (failed, "failed"),
            (total - failed - incomplete, "passed"),
            (incomplete, "skipped"),
            (int(error), "error"),
        )
        if count
    ]
    summary = ", ".join(outcomes) or "no tests ran"
    banner = (
        f" {summary} in {elapsed:.2f}s " f"({total} files, {diagnostics} diagnostics) "
    ).center(TERMINAL_WIDTH, "=")
    print(_styled(banner, bool(failed) or error, use_colour))


def _failure_message(exc: Exception) -> str:
    """Include Ruff's own explanation alongside its failed command and status."""
    return subprocess_error_message(exc)


def _publish(output: Path, result: Scan, error: str | None) -> bool:
    """Write collateral only when the destination cannot overwrite scanned code."""
    try:
        source_paths = set(result.files) | {
            str(Path(d[DIAGNOSTIC_FILENAME]).resolve()) for d in result.diagnostics
        }
        if str(output.resolve()) in source_paths:
            print(
                f"{COMMAND_NAME}: report destination is a scanned source file; "
                "refusing to overwrite it.",
                file=sys.stderr,
            )
            return False
        WruffJUnitReport.write_report(output, result, error)
    except (OSError, ValueError) as exc:
        print(f"{COMMAND_NAME}: cannot write report {output}: {exc}", file=sys.stderr)
        return False
    return True
