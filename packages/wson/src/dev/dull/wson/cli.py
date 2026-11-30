"""Read-only JSON validation with the suite's terminal and JUnit output."""

# The entry-point flow intentionally follows the other suite wrappers.
# pylint: disable=duplicate-code

import argparse
import platform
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
from dev.dull.wson import __version__
from dev.dull.wson.constants import (
    DEFAULT_DUPLICATE_POLICY,
    DEFAULT_REPORT,
    DUPLICATE_POLICIES,
)
from dev.dull.wson.reporting import WsonJUnitReport
from dev.dull.wson.runner import scan


def main(argv: list[str] | None = None) -> int:
    """Validate JSON syntax, warning on duplicate keys unless configured otherwise."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "paths",
        nargs="*",
        help="JSON files or directories; default: current directory.",
    )
    parser.add_argument(
        "-o", "--output", default=DEFAULT_REPORT, help="Destination JUnit report."
    )
    parser.add_argument(
        "--version", action="store_true", help="Show Wson and Python JSON versions."
    )
    duplicates = parser.add_mutually_exclusive_group()
    duplicates.add_argument(
        "--duplicate-keys",
        choices=DUPLICATE_POLICIES,
        default=DEFAULT_DUPLICATE_POLICY,
        help="Duplicate-key policy (default: warn).",
    )
    duplicates.add_argument(
        "--fail-on-duplicate-keys",
        dest="duplicate_keys",
        action="store_const",
        const="error",
        help="Treat duplicate keys as validation failures.",
    )
    args = parser.parse_args(argv)
    if args.version:
        print(f"wson {__version__} + {_backend()}")
        return 0
    return _run(args)


def _backend() -> str:
    return f"stdlib json (Python {platform.python_version()})"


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
            WsonJUnitReport, __version__, args.paths, None, output,
            tool_version=_backend(),
        )
        print(f"duplicate keys: {args.duplicate_keys}", flush=True)
        scan(args.paths, args.duplicate_keys, result)
    except (OSError, ValueError) as exc:
        error = str(exc)
    try:
        write_report_safely(WsonJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wson: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_pytest_collection(result)
    if error:
        print(f"wson: {error}", file=sys.stderr)
    print_pytest_summary(
        WsonJUnitReport, result, output, time.perf_counter() - started, error
    )
    return 2 if error else int(bool(result.diagnostics))
