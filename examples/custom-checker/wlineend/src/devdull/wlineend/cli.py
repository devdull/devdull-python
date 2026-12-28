"""Read-only final-newline checks with terminal and JUnit output."""

import argparse
import platform
import sys
import time
from pathlib import Path

from devdull.common.precommit import add_precommit_argument, resolve_tool_paths
from devdull.common.versions import print_version
from devdull.pytest import (
    FileScanResult,
    print_command_collection,
    print_pytest_start,
    print_pytest_summary,
    write_report_safely,
)
from devdull.wlineend import __version__
from devdull.wlineend.plugin import DEFAULT_REPORT, TOOL_NAME, tool
from devdull.wlineend.reporting import LineendJUnitReport
from devdull.wlineend.runner import scan


def main(argv: list[str] | None = None) -> int:
    """Check top-level text files for a final newline."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path(DEFAULT_REPORT),
        help="Destination JUnit report.",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="Show Wlineend and Python versions.",
    )
    add_precommit_argument(parser)
    args = parser.parse_args(argv)

    python_version = platform.python_version()
    if args.version:
        return print_version(TOOL_NAME, __version__, {"python": python_version})

    started = time.perf_counter()
    result = FileScanResult()
    error = None
    try:
        args.paths = []
        paths = resolve_tool_paths(args, tool)
        if args.pre_commit and not paths:
            return 0
        print_pytest_start(
            LineendJUnitReport,
            __version__,
            paths or ["."],
            None,
            args.output,
            tool_version=f"stdlib (Python {python_version})",
        )
        if paths:
            scan(Path.cwd(), result, [Path(path) for path in paths])
        else:
            scan(Path.cwd(), result)
    except ValueError as exc:
        error = str(exc)

    try:
        write_report_safely(LineendJUnitReport, args.output, result, error)
    except (OSError, ValueError) as exc:
        print(f"{TOOL_NAME}: cannot write report: {exc}", file=sys.stderr)
        return 2

    print_command_collection(result, LineendJUnitReport.TOOL_NAME)
    print_pytest_summary(
        LineendJUnitReport,
        result,
        args.output,
        time.perf_counter() - started,
        error,
    )
    return 2 if error else int(bool(result.diagnostics))
