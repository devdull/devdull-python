"""Command-line entry point for Wbandit."""

# These command-line entry points intentionally follow the same contract.
# pylint: disable=duplicate-code

import argparse
import subprocess
import sys
import time
import tomllib
from pathlib import Path

from devdull.common.discovery import add_platform_argument, resolve_platform_scan
from devdull.common.precommit import add_precommit_argument, resolve_tool_paths
from devdull.common.versions import print_version
from devdull.pytest import (
    CommandScanResult,
    print_command_collection,
    print_pytest_start,
    print_pytest_summary,
    write_report_safely,
)
from devdull.wbandit import __version__
from devdull.wbandit.plugin import tool
from devdull.wbandit.reporting import WbanditJUnitReport
from devdull.wbandit.runner import bandit_version, scan

DEFAULT_REPORT = "TEST-wbandit.xml"


def _project_config() -> str | None:
    """Find Bandit's settings in the working directory's pyproject."""
    project = Path("pyproject.toml")
    if not project.is_file():
        return None
    with project.open("rb") as stream:
        tools = tomllib.load(stream).get("tool")
    return (
        str(project.resolve())
        if isinstance(tools, dict) and "bandit" in tools
        else None
    )


def main(argv: list[str] | None = None) -> int:
    """Run Bandit and publish a per-file JUnit report."""
    parser = argparse.ArgumentParser(
        description=(
            "Scan Python security issues and report one pytest testcase per file."
        )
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
    add_precommit_argument(parser)
    add_platform_argument(parser)
    args = parser.parse_args(argv)
    if args.version:
        return print_version("wbandit", __version__, {"bandit": bandit_version()})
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
        config = args.config or _project_config()
        scope = resolve_platform_scan(args.platform)
        print_pytest_start(WbanditJUnitReport, __version__, args.paths, config, output)
        print(f"platform config: {scope.platform}", flush=True)
        scan(args.paths, config, result, args.include_virtualenvs, scope.folders)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        if isinstance(exc, subprocess.CalledProcessError):
            details = exc.stderr or exc.stdout
            error = f"{exc}\n{details.strip()}" if details else str(exc)
        else:
            error = str(exc)
    try:
        write_report_safely(WbanditJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wbandit: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_command_collection(result, "bandit")
    if error:
        print(f"wbandit: {error}", file=sys.stderr)
    print_pytest_summary(
        WbanditJUnitReport, result, output, time.perf_counter() - started, error
    )
    return 2 if error else int(bool(result.diagnostics))
