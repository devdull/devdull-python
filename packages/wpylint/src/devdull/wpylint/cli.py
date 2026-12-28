"""Run Pylint with per-file terminal results and JUnit XML."""

# These command-line entry points follow the same reporting contract.
# pylint: disable=duplicate-code

import argparse
import shlex
import sys
import time
from pathlib import Path

from devdull.common.discovery import add_platform_argument, resolve_platform_scan
from devdull.common.line_length import add_line_length_argument, toml_has_line_length
from devdull.common.precommit import add_precommit_argument, resolve_tool_paths
from devdull.common.versions import print_package_version
from devdull.pytest import (
    CommandScanResult,
    print_command_collection,
    print_pytest_start,
    print_pytest_summary,
    write_report_safely,
)
from devdull.wpylint import __version__
from devdull.wpylint.plugin import DEFAULT_REPORT, tool
from devdull.wpylint.reporting import PylintJUnitReport, print_rule_totals
from devdull.wpylint.runner import pylint_version, scan, tool_version


def main(argv: list[str] | None = None) -> int:
    """Run the audit and return a clean, findings or tooling status."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("paths", nargs="*", help="Python files or directories.")
    parser.add_argument("-c", "--rcfile", help="Pylint configuration file.")
    parser.add_argument("--enable", help="Comma-separated Pylint rules to enable.")
    parser.add_argument("--disable", help="Comma-separated Pylint rules to disable.")
    parser.add_argument(
        "-E",
        "--errors-only",
        action="store_true",
        help="Run Pylint in error-only mode.",
    )
    parser.add_argument("-o", "--output", default=DEFAULT_REPORT, help="JUnit report.")
    add_precommit_argument(parser)
    add_line_length_argument(parser)
    parser.add_argument(
        "--version", action="store_true", help="Show wrapper and Pylint versions."
    )
    add_platform_argument(parser)
    args = parser.parse_args(argv)
    if args.version:
        return print_package_version("wpylint", __version__, "pylint", pylint_version)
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
                f"Report destination must be an .xml file; writing to {output}."
            )
        options = [
            f"--{name}={value}"
            for name in ("rcfile", "disable", "enable")
            if (value := getattr(args, name))
        ]
        if args.errors_only:
            options.append("--errors-only")
        configured = args.rcfile or toml_has_line_length(
            Path("pyproject.toml"),
            ("tool", "pylint", "format"),
            "max-line-length",
        )
        if not configured:
            options.append(f"--max-line-length={args.line_length}")
        scope = resolve_platform_scan(args.platform)
        print_pytest_start(
            PylintJUnitReport,
            __version__,
            args.paths,
            args.rcfile,
            output,
            tool_version=tool_version,
            tool_arguments=shlex.join([*(args.paths or ["."]), *options]),
        )
        print(f"platform config: {scope.platform}", flush=True)
        scan(args.paths, options, result, scope.folders)
    except (OSError, ValueError) as exc:
        error = str(exc)
    try:
        write_report_safely(PylintJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wpylint: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_command_collection(result, "pylint")
    if error:
        print(f"wpylint: {error}", file=sys.stderr)
    print_pytest_summary(
        PylintJUnitReport, result, output, time.perf_counter() - started, error
    )
    if result.diagnostics:
        print_rule_totals(result.diagnostics)
    return 2 if error else int(bool(result.diagnostics))
