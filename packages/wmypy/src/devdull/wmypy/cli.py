"""Run mypy with per-file terminal results and JUnit XML."""

# pylint: disable=duplicate-code

import argparse
import shlex
import sys
import time
from pathlib import Path

from devdull.common.discovery import add_platform_argument, resolve_platform_scan
from devdull.common.precommit import add_precommit_argument, resolve_tool_paths
from devdull.common.versions import print_package_version
from devdull.pytest import (
    CommandScanResult,
    print_command_collection,
    print_pytest_start,
    print_pytest_summary,
    write_report_safely,
)
from devdull.wmypy import __version__
from devdull.wmypy.plugin import DEFAULT_REPORT, tool
from devdull.wmypy.reporting import MypyJUnitReport
from devdull.wmypy.runner import mypy_version, scan


def main(argv: list[str] | None = None) -> int:
    """Run the audit and return a clean, findings or tooling status."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("paths", nargs="*", help="Python files or directories.")
    parser.add_argument("-c", "--config-file", help="mypy configuration file.")
    parser.add_argument(
        "--strict", action="store_true", help="Enable mypy strict mode."
    )
    parser.add_argument(
        "--python-version", help="Target Python version for type checking."
    )
    parser.add_argument("-o", "--output", default=DEFAULT_REPORT, help="JUnit report.")
    parser.add_argument("--version", action="store_true", help="Show versions as JSON.")
    add_precommit_argument(parser)
    add_platform_argument(parser)
    args = parser.parse_args(argv)
    if args.version:
        return print_package_version("wmypy", __version__, "mypy", mypy_version)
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
            for name in ("config-file", "python-version")
            if (value := getattr(args, name.replace("-", "_"))) is not None
        ]
        if args.strict:
            options.append("--strict")
        scope = resolve_platform_scan(args.platform)
        print_pytest_start(
            MypyJUnitReport,
            __version__,
            args.paths,
            args.config_file,
            output,
            testpaths=", ".join(args.paths)
            or "mypy configuration or working directory",
            tool_arguments=shlex.join([*options, *args.paths]) or "(default)",
        )
        print(f"platform config: {scope.platform}", flush=True)
        scan(args.paths, options, result, scope.folders)
    except (OSError, ValueError) as exc:
        error = str(exc)
    try:
        write_report_safely(MypyJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wmypy: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_command_collection(result, "mypy")
    if error:
        print(f"wmypy: {error}", file=sys.stderr)
    print_pytest_summary(
        MypyJUnitReport, result, output, time.perf_counter() - started, error
    )
    return 2 if error else int(bool(result.diagnostics))
