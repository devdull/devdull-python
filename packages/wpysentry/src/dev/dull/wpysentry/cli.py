"""Command-line entry point for Wpysentry."""

# These command-line entry points intentionally follow the same contract.
# pylint: disable=duplicate-code

import argparse
import sys
import time
from pathlib import Path

from dev.dull.common.versions import print_version
from dev.dull.pytest import (
    CommandScanResult,
    print_command_collection,
    print_pytest_start,
    print_pytest_summary,
    write_report_safely,
)
from dev.dull.wpysentry import __version__
from dev.dull.wpysentry.reporting import WpysentryJUnitReport
from dev.dull.wpysentry.runner import pysentry_version, scan

DEFAULT_REPORT = "TEST-wpysentry.xml"


def main(argv: list[str] | None = None) -> int:
    """Audit projects and publish their JUnit results."""
    parser = argparse.ArgumentParser(
        description="Audit Python dependencies and report one testcase per project."
    )
    parser.add_argument("project", nargs="?", default=".", help="Project directory.")
    parser.add_argument("-c", "--config", help="PySentry TOML configuration.")
    parser.add_argument("-o", "--output", default=DEFAULT_REPORT, help="JUnit report.")
    parser.add_argument("--version", action="store_true", help="Show both versions.")
    args = parser.parse_args(argv)
    if args.version:
        return print_version(
            "wpysentry", __version__, {"pysentry-rs": pysentry_version()}
        )
    return _run(args)


def _run(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    result = CommandScanResult()
    output = Path(args.output)
    error = None
    try:
        if output.suffix.lower() != ".xml":
            output = Path(DEFAULT_REPORT)
            raise ValueError(
                f"Report destination must be an .xml file; writing to {output}."
            )
        print_pytest_start(
            WpysentryJUnitReport, __version__, [args.project], args.config, output
        )
        scan(args.project, args.config, result)
    except (OSError, ValueError) as exc:
        error = str(exc)
    try:
        write_report_safely(WpysentryJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wpysentry: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_command_collection(result, "pysentry-rs", unit="projects")
    if error:
        print(f"wpysentry: {error}", file=sys.stderr)
    print_pytest_summary(
        WpysentryJUnitReport,
        result,
        output,
        time.perf_counter() - started,
        error,
        unit="projects",
    )
    return 2 if error else int(bool(result.diagnostics))
