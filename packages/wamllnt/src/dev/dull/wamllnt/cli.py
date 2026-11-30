"""Command-line entry point for Wamllnt."""

# These command-line entry points intentionally follow the same contract.
# pylint: disable=duplicate-code

import argparse
import subprocess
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
from dev.dull.wamllnt import __version__
from dev.dull.wamllnt.reporting import WamllntJUnitReport
from dev.dull.wamllnt.runner import scan, yamllint_version

DEFAULT_REPORT = "TEST-wamllnt.xml"


def main(argv: list[str] | None = None) -> int:
    """Run yamllint and publish a per-file JUnit report."""
    parser = argparse.ArgumentParser(
        description="Lint YAML files and report one pytest testcase per file."
    )
    parser.add_argument("paths", nargs="*", help="Files or directories to scan.")
    parser.add_argument("-c", "--config", help="yamllint configuration file.")
    parser.add_argument(
        "-o", "--output", default=DEFAULT_REPORT, help="Destination JUnit report."
    )
    parser.add_argument("--version", action="store_true", help="Show both versions.")
    args = parser.parse_args(argv)
    if args.version:
        try:
            tool_version = yamllint_version()
        except PackageNotFoundError as exc:
            print(f"wamllnt: unable to determine yamllint version: {exc}", file=sys.stderr)
            return 2
        print(format_versions("wamllnt", __version__, "yamllint", tool_version))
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
            WamllntJUnitReport, __version__, args.paths, args.config, output
        )
        scan(args.paths, args.config, result)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        error = _error_message(exc)
    try:
        write_report_safely(WamllntJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wamllnt: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_pytest_collection(result)
    if error:
        print(f"wamllnt: {error}", file=sys.stderr)
    print_pytest_summary(
        WamllntJUnitReport,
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
