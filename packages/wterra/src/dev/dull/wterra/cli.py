"""Command-line entry point for Wterra."""

# These command-line entry points intentionally follow the same contract.
# pylint: disable=duplicate-code

import argparse
import subprocess
import sys
import time
from pathlib import Path

from dev.dull.pytest import (
    FileScanResult,
    print_pytest_collection,
    print_pytest_start,
    print_pytest_summary,
    write_report_safely,
)
from dev.dull.wterra import __version__
from dev.dull.wterra.reporting import WterraJUnitReport
from dev.dull.wterra.runner import scan, tool_versions

DEFAULT_REPORT = "TEST-wterra.xml"


def main(argv: list[str] | None = None) -> int:
    """Check Terraform formatting and lint, then publish a per-file JUnit report."""
    parser = argparse.ArgumentParser(
        description="Check Terraform formatting and TFLint read-only, reporting every file."
    )
    parser.add_argument("paths", nargs="*", help="Files or directories to scan.")
    parser.add_argument("-c", "--config", help="TFLint configuration file.")
    parser.add_argument(
        "-o", "--output", default=DEFAULT_REPORT, help="Destination JUnit report."
    )
    parser.add_argument(
        "--version", action="store_true", help="Show wrapper and tool versions."
    )
    args = parser.parse_args(argv)
    if args.version:
        print(f"wterra {__version__} + {tool_versions()}")
        return 0
    return _run(args)


def _run(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    result = FileScanResult()
    output = Path(args.output)
    error = None
    try:
        if output.suffix.lower() != ".xml":
            output = Path(DEFAULT_REPORT)
            raise ValueError(
                f"Report destination must be an .xml file; writing to {DEFAULT_REPORT}."
            )
        print_pytest_start(
            WterraJUnitReport, __version__, args.paths, args.config, output,
            tool_version=tool_versions,
        )
        scan(args.paths, args.config, result)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        error = _error_message(exc)
    try:
        write_report_safely(WterraJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wterra: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_pytest_collection(result)
    if error:
        print(f"wterra: {error}", file=sys.stderr)
    print_pytest_summary(
        WterraJUnitReport,
        result,
        output,
        time.perf_counter() - started,
        error,
    )
    return 2 if error else int(bool(result.diagnostics))


def _error_message(exc: Exception) -> str:
    if isinstance(exc, subprocess.CalledProcessError):
        details = exc.stderr or exc.stdout
        if details:
            return f"{exc}\n{details.strip()}"
    return str(exc)
