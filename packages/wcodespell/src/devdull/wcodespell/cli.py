"""Command-line entry point for Wcodespell."""

# These command-line entry points intentionally follow the same contract.
# pylint: disable=duplicate-code

import argparse
import subprocess
import sys
import time
from pathlib import Path

from devdull.common.precommit import add_precommit_argument, resolve_tool_paths
from devdull.common.versions import print_package_version
from devdull.pytest import (
    CommandScanResult,
    print_command_collection,
    print_pytest_start,
    print_pytest_summary,
    write_report_safely,
)
from devdull.wcodespell import __version__
from devdull.wcodespell.plugin import tool
from devdull.wcodespell.reporting import WcodespellJUnitReport
from devdull.wcodespell.runner import codespell_version, scan

DEFAULT_REPORT = "TEST-wcodespell.xml"


def main(argv: list[str] | None = None) -> int:
    """Run codespell and publish a per-file JUnit report."""
    parser = argparse.ArgumentParser(
        description="Check spelling and report one pytest testcase per file."
    )
    parser.add_argument("paths", nargs="*", help="Files or directories to scan.")
    parser.add_argument("-c", "--config", help="codespell INI or TOML configuration.")
    parser.add_argument("-o", "--output", default=DEFAULT_REPORT, help="JUnit report.")
    parser.add_argument("--version", action="store_true", help="Show both versions.")
    add_precommit_argument(parser)
    args = parser.parse_args(argv)
    if args.version:
        return print_package_version(
            "wcodespell", __version__, "codespell", codespell_version
        )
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
        print_pytest_start(
            WcodespellJUnitReport, __version__, args.paths, args.config, output
        )
        try:
            is_input = output.is_file() and any(
                Path(path).is_file() and Path(path).samefile(output)
                for path in args.paths
            )
        except OSError as exc:
            print(
                f"wcodespell: cannot check report destination {output}: {exc}",
                file=sys.stderr,
            )
            return 2
        if is_input:
            print(
                f"wcodespell: cannot write report {output}: "
                "report destination is a scanned source file",
                file=sys.stderr,
            )
            return 2
        scan(args.paths, args.config, result)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        if isinstance(exc, subprocess.CalledProcessError):
            details = exc.stderr or exc.stdout
            error = f"{exc}\n{details.strip()}" if details else str(exc)
        else:
            error = str(exc)
    try:
        write_report_safely(WcodespellJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wcodespell: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_command_collection(result, "codespell")
    if error:
        print(f"wcodespell: {error}", file=sys.stderr)
    print_pytest_summary(
        WcodespellJUnitReport, result, output, time.perf_counter() - started, error
    )
    return 2 if error else int(bool(result.diagnostics))
