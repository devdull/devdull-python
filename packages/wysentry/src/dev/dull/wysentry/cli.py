"""Command-line entry point for Wysentry."""

# These command-line entry points intentionally follow the same contract.
# pylint: disable=duplicate-code

import argparse
import sys
import time
from importlib.metadata import PackageNotFoundError
from pathlib import Path

from dev.dull.pytest import (
    FileScanResult,
    format_versions,
    print_pytest_collection,
    print_pytest_start,
    print_pytest_summary,
    write_report_safely,
)
from dev.dull.wysentry import __version__
from dev.dull.wysentry.reporting import WysentryJUnitReport
from dev.dull.wysentry.runner import pysentry_version, scan

DEFAULT_REPORT = "TEST-wysentry.xml"


def main(argv: list[str] | None = None) -> int:
    """Audit a project and publish its JUnit result."""
    parser = argparse.ArgumentParser(
        description="Audit Python dependencies and report one testcase per project."
    )
    parser.add_argument("project", nargs="?", default=".", help="Project directory.")
    parser.add_argument("-c", "--config", help="PySentry TOML configuration.")
    parser.add_argument("-o", "--output", default=DEFAULT_REPORT, help="JUnit report.")
    parser.add_argument("--version", action="store_true", help="Show both versions.")
    args = parser.parse_args(argv)
    if args.version:
        try:
            tool_version = pysentry_version()
        except PackageNotFoundError as exc:
            print(
                f"wysentry: unable to determine PySentry version: {exc}",
                file=sys.stderr,
            )
            return 2
        print(format_versions("wysentry", __version__, "pysentry-rs", tool_version))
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
                f"Report destination must be an .xml file; writing to {output}."
            )
        print_pytest_start(
            WysentryJUnitReport, __version__, [args.project], args.config, output
        )
        scan(args.project, args.config, result)
    except (OSError, ValueError) as exc:
        error = str(exc)
    try:
        write_report_safely(WysentryJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wysentry: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_pytest_collection(result, unit="projects")
    if error:
        print(f"wysentry: {error}", file=sys.stderr)
    print_pytest_summary(
        WysentryJUnitReport,
        result,
        output,
        time.perf_counter() - started,
        error,
        unit="projects",
    )
    return 2 if error else int(bool(result.diagnostics))
