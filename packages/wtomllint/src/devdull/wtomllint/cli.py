"""Run tomllint and publish per-file results and JUnit XML."""

# pylint: disable=duplicate-code

import argparse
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
from devdull.wtomllint import __version__
from devdull.wtomllint.plugin import DEFAULT_REPORT, tool
from devdull.wtomllint.reporting import WtomllintJUnitReport
from devdull.wtomllint.runner import scan, tomllint_version


def main(argv: list[str] | None = None) -> int:
    """Return a clean, findings, or tooling-error status."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("paths", nargs="*", help="TOML files or directories to scan.")
    parser.add_argument("-o", "--output", default=DEFAULT_REPORT, help="JUnit report.")
    parser.add_argument("--version", action="store_true", help="Show versions as JSON.")
    add_platform_argument(parser)
    add_precommit_argument(parser)
    args = parser.parse_args(argv)
    if args.version:
        return print_package_version(
            "wtomllint", __version__, "tomllint", tomllint_version
        )
    return _run(args)


def _run(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    result = CommandScanResult()
    output = Path(args.output)
    error = None
    try:
        paths = resolve_tool_paths(args, tool)
        if args.pre_commit and not paths:
            return 0
        if output.suffix.lower() != ".xml":
            output = Path(DEFAULT_REPORT)
            raise ValueError(
                f"Report destination must be an .xml file; writing to {output}."
            )
        scope = resolve_platform_scan(args.platform)
        print_pytest_start(WtomllintJUnitReport, __version__, paths, None, output)
        print(f"platform config: {scope.platform}", flush=True)
        scan(paths, scope.folders, result)
    except (OSError, ValueError) as exc:
        error = str(exc)
    try:
        write_report_safely(WtomllintJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wtomllint: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_command_collection(result, "tomllint")
    if error:
        print(f"wtomllint: {error}", file=sys.stderr)
    print_pytest_summary(
        WtomllintJUnitReport, result, output, time.perf_counter() - started, error
    )
    return 2 if error else int(bool(result.diagnostics))
