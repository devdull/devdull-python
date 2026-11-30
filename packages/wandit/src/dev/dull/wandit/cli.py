"""Command-line entry point for Wandit."""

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
from dev.dull.wandit import __version__
from dev.dull.wandit.reporting import WanditJUnitReport
from dev.dull.wandit.runner import bandit_version, scan

DEFAULT_REPORT = "TEST-wandit.xml"


def main(argv: list[str] | None = None) -> int:
    """Run Bandit and publish a per-file JUnit report."""
    parser = argparse.ArgumentParser(
        description="Scan Python security issues and report one pytest testcase per file."
    )
    parser.add_argument("paths", nargs="*", help="Files or directories to scan.")
    parser.add_argument(
        "-c", "--config", help="Bandit INI, YAML or TOML configuration."
    )
    parser.add_argument("-o", "--output", default=DEFAULT_REPORT, help="JUnit report.")
    parser.add_argument(
        "--include-virtualenvs",
        action="store_true",
        help="Include virtual environment directories in the scan.",
    )
    parser.add_argument("--version", action="store_true", help="Show both versions.")
    args = parser.parse_args(argv)
    if args.version:
        try:
            tool_version = bandit_version()
        except PackageNotFoundError as exc:
            print(f"wandit: unable to determine Bandit version: {exc}", file=sys.stderr)
            return 2
        print(format_versions("wandit", __version__, "bandit", tool_version))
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
            WanditJUnitReport, __version__, args.paths, args.config, output
        )
        scan(args.paths, args.config, result, args.include_virtualenvs)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        if isinstance(exc, subprocess.CalledProcessError):
            details = exc.stderr or exc.stdout
            error = f"{exc}\n{details.strip()}" if details else str(exc)
        else:
            error = str(exc)
    try:
        write_report_safely(WanditJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wandit: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_pytest_collection(result)
    if error:
        print(f"wandit: {error}", file=sys.stderr)
    print_pytest_summary(
        WanditJUnitReport, result, output, time.perf_counter() - started, error
    )
    return 2 if error else int(bool(result.diagnostics))
