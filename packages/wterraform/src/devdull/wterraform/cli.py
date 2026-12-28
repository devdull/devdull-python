"""Command-line entry point for Wterraform."""

# These command-line entry points intentionally follow the same contract.
# pylint: disable=duplicate-code

import argparse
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
from devdull.wterraform import __version__
from devdull.wterraform.plugin import tool
from devdull.wterraform.reporting import WterraformJUnitReport
from devdull.wterraform.runner import backend_versions, scan, tool_versions

DEFAULT_REPORT = "TEST-wterraform.xml"


def main(argv: list[str] | None = None) -> int:
    """Check Terraform formatting and lint, then publish a per-file JUnit report."""
    parser = argparse.ArgumentParser(
        description=(
            "Check Terraform formatting and TFLint read-only, reporting every file."
        )
    )
    parser.add_argument("paths", nargs="*", help="Files or directories to scan.")
    parser.add_argument("-c", "--config", help="TFLint configuration file.")
    parser.add_argument(
        "-o", "--output", default=DEFAULT_REPORT, help="Destination JUnit report."
    )
    parser.add_argument(
        "--version", action="store_true", help="Show wrapper and tool versions."
    )
    add_precommit_argument(parser)
    args = parser.parse_args(argv)
    if args.version:
        return print_version("wterraform", __version__, backend_versions())
    return _run(args)


def _run(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    result = CommandScanResult()
    output = Path(args.output)
    error = None
    try:
        args.paths = resolve_tool_paths(args, tool)
        if args.pre_commit and not args.paths:
            return 0
        if output.suffix.lower() != ".xml":
            output = Path(DEFAULT_REPORT)
            raise ValueError(
                f"Report destination must be an .xml file; writing to {DEFAULT_REPORT}."
            )
        print_pytest_start(
            WterraformJUnitReport,
            __version__,
            args.paths,
            args.config,
            output,
            tool_version=tool_versions,
        )
        scan(args.paths, args.config, result)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        error = _error_message(exc)
    try:
        write_report_safely(WterraformJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wterraform: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_command_collection(result, "terraform + tflint")
    if error:
        print(f"wterraform: {error}", file=sys.stderr)
    print_pytest_summary(
        WterraformJUnitReport,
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
