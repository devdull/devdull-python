"""Command-line entry point for Wpysentry."""

# These command-line entry points intentionally follow the same contract.
# pylint: disable=duplicate-code

import argparse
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
from devdull.wpysentry import __version__
from devdull.wpysentry.plugin import tool
from devdull.wpysentry.reporting import WpysentryJUnitReport
from devdull.wpysentry.runner import pysentry_version, scan
from devdull.wpysentry.workspace import project_directories, resolve_workspace_selection

DEFAULT_REPORT = "TEST-wpysentry.xml"


def main(argv: list[str] | None = None) -> int:
    """Audit projects and publish their JUnit results."""
    parser = argparse.ArgumentParser(
        description="Audit Python dependencies and report one testcase per project."
    )
    parser.add_argument("project", nargs="?", default=".", help="Project directory.")
    parser.add_argument("-c", "--config", help="PySentry TOML configuration.")
    parser.add_argument("-o", "--output", default=DEFAULT_REPORT, help="JUnit report.")
    parser.add_argument("--version", action="store_true", help="Show both versions.")
    add_precommit_argument(parser)
    args = parser.parse_args(argv)
    if args.version:
        return print_version(
            "wpysentry", __version__, {"pysentry-rs": pysentry_version()}
        )
    args.paths = [] if args.project == "." else [args.project]
    try:
        selected = resolve_tool_paths(args, tool)
    except ValueError as exc:
        print(f"wpysentry: {exc}", file=sys.stderr)
        return 2
    if args.pre_commit and not selected:
        return 0
    projects = (
        _selected_projects(selected)
        if args.pre_commit
        else [args.project]
    )
    return _run(args, list(dict.fromkeys(projects)))


def _selected_projects(selected: list[str]) -> list[str]:
    """Order selected precommit projects like a full workspace discovery."""
    selections = [resolve_workspace_selection(Path(path)) for path in selected]
    roots = sorted({selection.root for selection in selections})
    ordered: list[str] = []
    for root in roots:
        members = sorted(
            selection.project
            for selection in selections
            if selection.root == root
        )
        if set(members) >= set(project_directories(root)):
            ordered.append(str(root))
        else:
            ordered.extend(str(path) for path in members)
    return list(dict.fromkeys(ordered))


def _run(args: argparse.Namespace, projects: list[str]) -> int:
    started = time.perf_counter()
    result = CommandScanResult()
    output = Path(args.output)
    error = None
    try:
        if output.suffix.lower() != ".xml":
            output = Path(DEFAULT_REPORT)
            raise ValueError(
                f"Report destination must be an .xml file; writing to {output}."
            )
        print_pytest_start(
            WpysentryJUnitReport, __version__, projects, args.config, output
        )
        for project in projects:
            scan(project, args.config, result)
    except (OSError, ValueError) as exc:
        error = str(exc)
    try:
        write_report_safely(WpysentryJUnitReport, output, result, error)
    except (OSError, ValueError) as exc:
        print(f"wpysentry: cannot write report {output}: {exc}", file=sys.stderr)
        return 2
    print_command_collection(result, "pysentry-rs", unit="projects")
    if error:
        print(f"wpysentry: {error}", file=sys.stderr)
    print_pytest_summary(
        WpysentryJUnitReport,
        result,
        output,
        time.perf_counter() - started,
        error,
        unit="projects",
    )
    return 2 if error else int(bool(result.diagnostics))
