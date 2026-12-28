"""Run Checkov as a read-only /dev/dull Terraform checker."""

import argparse
import shlex
import subprocess
import sys
import time
from pathlib import Path

from devdull.common.precommit import add_precommit_argument, resolve_tool_paths
from devdull.common.versions import print_version
from devdull.pytest import (
    CommandScanResult,
    print_command_collection,
    print_pytest_start,
    print_pytest_summary,
    write_report_safely,
)
from devdull.wcheckov import __version__
from devdull.wcheckov.plugin import DEFAULT_REPORT, tool
from devdull.wcheckov.reporting import WcheckovJUnitReport
from devdull.wcheckov.runner import checkov_version, scan, tool_version


def main(argv: list[str] | None = None) -> int:
    """Publish the Checkov audit and return its normalized process status."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("paths", nargs="*", help="Terraform .tf files or directories.")
    parser.add_argument("-o", "--output", default=DEFAULT_REPORT, help="JUnit report.")
    parser.add_argument("--check", help="Comma-separated Checkov check IDs to run.")
    parser.add_argument(
        "--skip-check", help="Comma-separated Checkov check IDs to skip."
    )
    parser.add_argument(
        "--version", action="store_true", help="Show wrapper and Checkov versions."
    )
    add_precommit_argument(parser)
    args = parser.parse_args(argv)
    if args.version:
        return print_version("wcheckov", __version__, {"checkov": checkov_version()})
    checks = [
        f"{name}={value}"
        for name, value in (("--check", args.check), ("--skip-check", args.skip_check))
        if value
    ]
    try:
        paths = resolve_tool_paths(args, tool)
    except ValueError as exc:
        print(f"wcheckov: {exc}", file=sys.stderr)
        return 2
    if args.pre_commit and not paths:
        return 0
    return _run(paths, checks, Path(args.output))


def _run(paths: list[str], checks: list[str], output: Path) -> int:
    started = time.perf_counter()
    result = CommandScanResult()
    error = None
    try:
        if output.suffix.lower() != ".xml":
            output = Path(DEFAULT_REPORT)
            raise ValueError(
                f"Report destination must be an .xml file; writing to {output}."
            )
        print_pytest_start(
            WcheckovJUnitReport,
            __version__,
            paths,
            "built-in Checkov policies",
            output,
            tool_version=tool_version,
            tool_arguments=shlex.join([*paths, *checks]) or ". (default)",
        )
        scan(paths, checks, result)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        error = str(exc)
    try:
        write_report_safely(WcheckovJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wcheckov: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_command_collection(result, "checkov")
    if error:
        print(f"wcheckov: {error}", file=sys.stderr)
    print_pytest_summary(
        WcheckovJUnitReport, result, output, time.perf_counter() - started, error
    )
    return 2 if error else int(bool(result.diagnostics))
