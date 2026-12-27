"""Command-line entry point for Wpymarkdown."""

# These command-line entry points intentionally follow the same contract.
# pylint: disable=duplicate-code

import argparse
import sys
import time
from pathlib import Path

from pymarkdown.api import PyMarkdownApiException

from dev.dull.common.versions import print_package_version
from dev.dull.pytest import (
    FileScanResult,
    print_command_collection,
    print_pytest_start,
    print_pytest_summary,
    write_report_safely,
)
from dev.dull.wpymarkdown import __version__
from dev.dull.wpymarkdown.reporting import WpymarkdownJUnitReport
from dev.dull.wpymarkdown.runner import pymarkdown_version, scan

DEFAULT_REPORT = "TEST-wpymarkdown.xml"


def main(argv: list[str] | None = None) -> int:
    """Run PyMarkdown and publish a per-file JUnit report."""
    parser = argparse.ArgumentParser(
        description="Lint Markdown files and report one pytest testcase per file."
    )
    parser.add_argument("paths", nargs="*", help="Files or directories to scan.")
    parser.add_argument("-c", "--config", help="PyMarkdown configuration file.")
    parser.add_argument(
        "-o", "--output", default=DEFAULT_REPORT, help="Destination JUnit report."
    )
    parser.add_argument("--version", action="store_true", help="Show both versions.")
    args = parser.parse_args(argv)
    if args.version:
        return print_package_version(
            "wpymarkdown", __version__, "pymarkdownlnt", pymarkdown_version
        )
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
            WpymarkdownJUnitReport, __version__, args.paths, args.config, output
        )
        scan(args.paths, args.config, result)
    except PyMarkdownApiException as exc:
        error = exc.reason
    except (OSError, ValueError) as exc:
        error = str(exc)
    try:
        write_report_safely(WpymarkdownJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wpymarkdown: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_command_collection(result, "pymarkdownlnt")
    if error:
        print(f"wpymarkdown: {error}", file=sys.stderr)
    print_pytest_summary(
        WpymarkdownJUnitReport,
        result,
        output,
        time.perf_counter() - started,
        error,
    )
    return 2 if error else int(bool(result.diagnostics))
