"""List installed capabilities or run wrappers with their defaults."""

# pylint: disable=too-many-lines

import argparse
import json
import os
import platform
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from contextlib import chdir, redirect_stdout
from dataclasses import replace
from enum import StrEnum
from pathlib import Path
from typing import IO

from defusedxml import ElementTree as ET  # type: ignore[import-untyped]
from devdull.common.constants import MAX_LINE_LENGTH, TEXT_ENCODING
from devdull.common.discovery import (
    PlatformScan,
    add_platform_argument,
    resolve_platform_scan,
)
from devdull.common.precommit import StagedInventory, staged_inventory
from devdull.common.tool_modes import ToolMode, load_tool_modes
from devdull.common.tools import Tool
from devdull.common.versions import ToolVersion, parse_tool_version
from devdull.orchestrator import __version__
from devdull.orchestrator.coverage import ProjectCoverage
from devdull.orchestrator.discovery import Capability, discover
from devdull.orchestrator.outdated import show_outdated
from devdull.orchestrator.precommit import (
    capable_with_files,
    print_selected_changes,
    selected_paths,
)
from devdull.orchestrator.warnings import write_warnings

WORKER_MODULE = "devdull.orchestrator.worker"
VERSION_TIMEOUT_SECONDS = 15
_OUTPUT_LOCK = threading.Lock()


class _RunStatus(StrEnum):
    PASSED = "PASSED"
    FAILED = "FAILED"
    ERROR = "ERROR"
    UNAVAILABLE = "UNAVAILABLE"
    WARNING = "WARNING"


class _ShowVersions(argparse.Action):  # pylint: disable=too-few-public-methods
    """Print controller and wrapper versions as JSON."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        try:
            with redirect_stdout(sys.stderr):
                capabilities, _ = _configured_capabilities()
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        print(
            json.dumps(
                {
                    "name": "devdull-python",
                    "version": __version__,
                    "tools": [_tool_version(capability) for capability in capabilities],
                },
                indent=2,
            )
        )
        parser.exit()


def main(argv: list[str] | None = None) -> int:
    """Expose optional orchestration without changing standalone tool commands."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    workflows = parser.add_mutually_exclusive_group(required=True)
    workflows.add_argument(
        "--version",
        action=_ShowVersions,
        nargs=0,
        help="Show controller, installed wrapper, and backend versions as JSON.",
    )
    workflows.add_argument(
        "--check",
        nargs=argparse.REMAINDER,
        help="Run available registrations with defaults. See --check --help.",
    )
    workflows.add_argument(
        "--pre-commit",
        action="store_true",
        help="Check staged files with all capable wrappers.",
    )
    workflows.add_argument(
        "--list",
        nargs=argparse.REMAINDER,
        help="Show installed tools and dependency readiness. See --list --help.",
    )
    workflows.add_argument(
        "--outdated",
        nargs=argparse.REMAINDER,
        help="Check for allowed backend updates. See --outdated --help.",
    )
    args = _configure_workflow(parser.prog, parser.parse_args(argv))
    try:
        return _dispatch_in_package(args)
    except (OSError, ValueError) as exc:
        print(" ERRORS ".center(80, "="), file=sys.stderr)
        print(f"devdull-python: {exc}", file=sys.stderr)
        return 2


def _parse_list_args(prog: str, argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog=f"{prog} --list",
        description="Show installed tools and dependency readiness.",
        allow_abbrev=False,
    )
    parser.set_defaults(command="list")
    output = parser.add_mutually_exclusive_group()
    output.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Include package locations, interpreter and executable paths.",
    )
    output.add_argument(
        "--json", action="store_true", help="Output capability details as JSON."
    )
    return parser.parse_args(argv)


def _parse_outdated_args(prog: str, argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog=f"{prog} --outdated",
        description="Check for allowed backend updates.",
        allow_abbrev=False,
    )
    parser.set_defaults(command="outdated")
    parser.add_argument("tools", nargs="*", help="Tool names; default: all installed.")
    parser.add_argument(
        "--json", action="store_true", help="Output backend versions as JSON."
    )
    return parser.parse_args(argv)


def _parse_check_args(prog: str, argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog=f"{prog} --check",
        description="Run available registrations with defaults.",
        allow_abbrev=False,
    )
    parser.set_defaults(command="check", pre_commit=False)
    parser.add_argument(
        "tools",
        nargs="*",
        help="Tool names; default: all installed, sorted by name.",
    )
    parser.add_argument(
        "--package",
        type=Path,
        metavar="DIR",
        help="Run in a package directory and apply its tool mode overrides.",
    )
    parser.add_argument(
        "-j",
        "--jobs",
        type=_positive_integer,
        default=os.cpu_count() or 1,
        help="Maximum simultaneous tools (default: CPU count; 1 runs sequentially).",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop starting tools after a tooling error; findings do not stop the run.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Write each tool's JUnit report into this directory.",
    )
    parser.add_argument(
        "--summary-markdown",
        type=Path,
        metavar="PATH",
        help="Write the controller summary to a Markdown file.",
    )
    add_platform_argument(parser)
    return parser.parse_args(argv)


def _dispatch_in_package(args: argparse.Namespace) -> int:
    package = getattr(args, "package", None)
    if package is None:
        return _dispatch(args)
    package = package.expanduser().resolve()
    if not (package / "pyproject.toml").is_file():
        raise ValueError(f"Package directory must contain pyproject.toml: {package}")
    for option in ("output_dir", "summary_markdown"):
        if (destination := getattr(args, option)) is not None:
            setattr(args, option, destination.expanduser().resolve())
    with chdir(package):
        return _dispatch(args)


def _dispatch(args: argparse.Namespace) -> int:
    if args.command in ("list", "outdated") and args.json:
        with redirect_stdout(sys.stderr):
            capabilities, installed = _configured_capabilities()
    else:
        capabilities, installed = _configured_capabilities()
    if args.command == "list":
        if args.json:
            _print_json(capabilities)
        else:
            _list(capabilities, args.verbose)
        return 0
    selected = (
        []
        if installed and not capabilities and not args.tools
        else _select(capabilities, args.tools)
    )
    if args.command == "outdated":
        return show_outdated(
            selected,
            lambda capability: _tool_version(capability)["backends"],
            as_json=args.json,
        )
    if not selected:
        print("No enabled tools.")
        return 0
    if args.pre_commit:
        inventory = staged_inventory()
        selected = capable_with_files(selected, inventory)
        if not selected:
            print("No installed tool has staged files to inspect.")
            return 0
        args.pre_commit_paths = selected_paths(selected, inventory)
    scope = (
        resolve_platform_scan(args.platform)
        if any(
            capability.tool
            and not capability.problem
            and capability.tool.accepts_platform_scope
            for capability in selected
        )
        else None
    )
    if args.summary_markdown and args.summary_markdown.suffix.lower() != ".md":
        raise ValueError("Markdown summary destination must end in .md.")
    output_dir = _prepare_reports(selected, args.output_dir)
    coverage = ProjectCoverage.create(selected, output_dir, args.summary_markdown)
    if args.pre_commit:
        return _run_precommit(selected, args, scope, inventory)
    return _run(selected, args, coverage, scope)


def _configured_capabilities() -> tuple[list[Capability], bool]:
    """Apply project modes consistently to all controller commands."""
    modes = load_tool_modes()
    installed = discover()
    configured = [
        replace(capability, mode=modes.get(capability.name, ToolMode.ENABLE))
        for capability in installed
        if modes.get(capability.name) is not ToolMode.DISABLE
    ]
    return configured, bool(installed)


def _configure_workflow(prog: str, args: argparse.Namespace) -> argparse.Namespace:
    """Parse the workflow arguments or configure a staged-file scan."""
    if args.check is not None:
        return _parse_check_args(prog, args.check)
    if args.list is not None:
        return _parse_list_args(prog, args.list)
    if args.outdated is not None:
        return _parse_outdated_args(prog, args.outdated)
    return argparse.Namespace(
        command="check",
        pre_commit=True,
        tools=[],
        jobs=1,
        fail_fast=False,
        output_dir=None,
        summary_markdown=None,
        platform=None,
    )


def _run_precommit(
    selected: list[Capability],
    args: argparse.Namespace,
    scope: PlatformScan | None,
    inventory: StagedInventory,
) -> int:
    """Run a staged-file check without leaving per-tool reports in the tree."""
    print_selected_changes(selected, inventory)
    with tempfile.TemporaryDirectory(prefix="devdull-pre-commit-") as directory:
        args.output_dir = Path(directory)
        output_dir = _prepare_reports(selected, args.output_dir)
        coverage = ProjectCoverage.create(selected, output_dir, None)
        return _run(selected, args, coverage, scope)


def _prepare_reports(
    capabilities: list[Capability], directory: Path | None
) -> Path | None:
    if directory is None:
        return None
    filenames = []
    for capability in capabilities:
        if capability.tool is None or capability.problem:
            continue
        filename = capability.tool.report_filename
        if (
            not filename
            or Path(filename).name != filename
            or Path(filename).suffix.lower() != ".xml"
        ):
            raise ValueError(
                f"{capability.name}: a single .xml report filename must be "
                "registered to use --output-dir"
            )
        filenames.append(filename.casefold())
    if len(filenames) != len(set(filenames)):
        raise ValueError("Selected tools declare conflicting JUnit report filenames.")
    directory = directory.expanduser().resolve()
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _positive_integer(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def _print_json(capabilities: list[Capability]) -> None:
    ready = sum(not capability.problem for capability in capabilities)
    tools = [
        {
            "name": capability.name,
            "version": capability.version,
            "status": "UNAVAILABLE" if capability.problem else "READY",
            "description": capability.tool.description if capability.tool else None,
            "distribution": capability.distribution,
            "location": capability.location,
            "report_filename": (
                capability.tool.report_filename if capability.tool else None
            ),
            "executables": dict(item.split(": ", 1) for item in capability.executables),
            "problem": capability.problem or None,
        }
        for capability in capabilities
    ]
    print(
        json.dumps(
            {
                "python": sys.executable,
                "tools": tools,
                "summary": {
                    "total": len(tools),
                    "ready": ready,
                    "unavailable": len(tools) - ready,
                },
            },
            indent=2,
        )
    )


def _list(capabilities: list[Capability], verbose: bool) -> None:
    print("/dev/dull capabilities\n")
    if not capabilities:
        print("No registered tools installed in this Python environment.")
        return
    _print_capability_table(capabilities)
    ready = sum(not capability.problem for capability in capabilities)
    unavailable = len(capabilities) - ready
    print(f"\n{len(capabilities)} tools: {ready} ready, {unavailable} unavailable")
    for capability in capabilities:
        if capability.problem:
            print(f"  {capability.name}: {capability.problem}")
    if verbose:
        _print_capability_details(capabilities)
    else:
        print("Use 'devdull-python --list --verbose' for package and executable paths.")


def _print_capability_table(capabilities: list[Capability]) -> None:
    rows = [("Tool", "Version", "Status", "Description")]
    rows.extend(
        (
            capability.name,
            capability.version,
            "UNAVAILABLE" if capability.problem else "READY",
            (
                capability.tool.description
                if capability.tool
                else "Registration could not be loaded"
            ),
        )
        for capability in capabilities
    )
    widths = [max(len(cell) for cell in column) for column in zip(*rows)]
    for index, row in enumerate(rows):
        print("  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip())
        if index == 0:
            print("  ".join("-" * width for width in widths))


def _print_capability_details(capabilities: list[Capability]) -> None:
    print(f"\nPython: {sys.executable}")
    for capability in capabilities:
        print(f"\n{capability.name}")
        print(f"  package: {capability.distribution}")
        print(f"  location: {capability.location}")
        for executable in capability.executables:
            print(f"  {executable}")


def _select(capabilities: list[Capability], names: list[str]) -> list[Capability]:
    if not capabilities:
        raise ValueError(
            "No registered tools installed; install a /dev/dull wrapper first."
        )
    if len(names) != len(set(names)):
        raise ValueError("Each tool may be selected only once.")
    unknown = set(names) - {capability.name for capability in capabilities}
    if unknown:
        raise ValueError(f"Unknown tools: {', '.join(sorted(unknown))}")
    return (
        [
            capability
            for name in names
            for capability in capabilities
            if capability.name == name
        ]
        if names
        else capabilities
    )


def _worker_command(tool: Tool, *arguments: str) -> list[str]:
    return [
        sys.executable,
        "-m",
        WORKER_MODULE,
        tool.entry_point,
        tool.name,
        *arguments,
    ]


def _tool_version(capability: Capability) -> ToolVersion:
    version = capability.version
    backends: dict[str, str | None] = {}
    problem = capability.problem
    if capability.tool is not None and capability.tool.supports_version:
        try:
            result = subprocess.run(
                _worker_command(capability.tool, "--version"),
                capture_output=True,
                encoding=TEXT_ENCODING,
                errors="replace",
                timeout=VERSION_TIMEOUT_SECONDS,
                check=False,
            )
            details = parse_tool_version(result.stdout, capability.name)
            if details is not None:
                version = details["version"]
                backends = details["backends"]
            if result.returncode:
                problem = (
                    problem or f"version query exited with code {result.returncode}"
                )
            elif not (result.stdout.strip() or result.stderr.strip()):
                problem = problem or "version query produced no output"
        except subprocess.TimeoutExpired:
            problem = problem or "version query timed out"
        except OSError as exc:
            problem = problem or str(exc)
    if problem:
        print(f"devdull-python: {capability.name}: {problem}", file=sys.stderr)
    return {
        "name": capability.name,
        "version": version,
        "backends": backends,
    }


def _invoke(
    capability: Capability,
    output_dir: Path | None,
    scope: PlatformScan | None,
    pre_commit: bool = False,
    pre_commit_paths: list[str] | None = None,
) -> tuple[int, _RunStatus, str, str]:
    if capability.problem or capability.tool is None:
        return (
            2,
            _RunStatus.UNAVAILABLE,
            "",
            f"devdull-python: {capability.name}: {capability.problem}\n",
        )
    try:
        arguments = _worker_arguments(
            capability.tool, output_dir, pre_commit, pre_commit_paths
        )
        environment = os.environ.copy()
        if scope is not None and capability.tool.accepts_platform_scope:
            environment.update(scope.worker_environment())
        command = _worker_command(capability.tool, *arguments)
        displayed = (
            subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)
        )
        if not pre_commit:
            with _OUTPUT_LOCK:
                heading = f"devdull-python [--check {capability.name}]"
                print(f"{heading}: {displayed}", flush=True)
        code, stdout, stderr = _capture_tool(
            capability.name, command, environment, pre_commit
        )
    except (OSError, ValueError) as exc:
        return 2, _RunStatus.ERROR, "", f"devdull-python: {capability.name}: {exc}\n"
    status = {0: _RunStatus.PASSED, 1: _RunStatus.FAILED}.get(code, _RunStatus.ERROR)
    return code, status, stdout, stderr


def _worker_arguments(
    tool: Tool,
    output_dir: Path | None,
    pre_commit: bool,
    pre_commit_paths: list[str] | None = None,
) -> list[str]:
    """Build wrapper options owned by the controller."""
    arguments = []
    if tool.supports_line_length:
        arguments.append(f"--line-length={MAX_LINE_LENGTH}")
    if output_dir is not None:
        if tool.report_filename is None:
            raise ValueError("No JUnit report filename registered")
        arguments.extend([tool.report_option, str(output_dir / tool.report_filename)])
    if pre_commit:
        if pre_commit_paths is None:
            arguments.append("--pre-commit")
        else:
            arguments.extend(pre_commit_paths)
    return arguments


def _capture_tool(
    name: str,
    command: list[str],
    environment: dict[str, str],
    pre_commit: bool = False,
) -> tuple[int, str, str]:
    """Run one worker while streaming its session header and capturing the rest."""
    with (
        tempfile.TemporaryFile(
            mode="w+t", encoding=TEXT_ENCODING, errors="replace"
        ) as out,
        tempfile.TemporaryFile(
            mode="w+t", encoding=TEXT_ENCODING, errors="replace"
        ) as err,
    ):
        with subprocess.Popen(
            command,
            cwd=Path.cwd(),
            env=environment,
            stdout=subprocess.PIPE,
            stderr=err,
            text=True,
            encoding=TEXT_ENCODING,
            errors="replace",
        ) as process:
            if process.stdout is None:
                raise OSError("Unable to capture tool output")
            if pre_commit:
                for line in process.stdout:
                    out.write(line)
            else:
                _read_output(name, process.stdout, out)
            code = process.wait()
        out.seek(0)
        err.seek(0)
        return code, out.read(), err.read()


def _read_output(name: str, stream: IO[str], output: IO[str]) -> None:
    """Display a wrapper's initial session header; keep later output grouped."""
    header: list[str] | None = []
    for line in stream:
        if header is None:
            output.write(line)
            continue
        if not header and not (
            line.startswith("=") and f"{name.capitalize()} session starts" in line
        ):
            output.write(line)
            continue
        header.append(line)
        if line.startswith("report: JUnit XML --"):
            with _OUTPUT_LOCK:
                print("".join(header), end="", flush=True)
            header = None
        elif len(header) >= 50:
            output.writelines(header)
            header = None
    if header:
        output.writelines(header)


def _show_output(name: str, status: _RunStatus, stdout: str, stderr: str) -> None:
    with _OUTPUT_LOCK:
        if stdout:
            print("\n" + f" {name} output ".center(80, "="))
            print(stdout, end="" if stdout.endswith("\n") else "\n", flush=True)
        if stderr:
            section = {
                _RunStatus.ERROR: "ERRORS",
                _RunStatus.UNAVAILABLE: "ERRORS",
                _RunStatus.WARNING: "WARNINGS",
            }.get(status, "stderr")
            print("\n" + f" {section} [{name}] ".center(80, "="), file=sys.stderr)
            print(
                stderr,
                end="" if stderr.endswith("\n") else "\n",
                file=sys.stderr,
                flush=True,
            )


def _print_run_start(
    capabilities: list[Capability],
    jobs: int,
    coverage: ProjectCoverage,
    scope: PlatformScan | None,
    pre_commit: bool = False,
) -> None:
    if pre_commit:
        print(
            f"devdull-python --pre-commit: {len(capabilities)} linters "
            "(staged files; supported file types only)",
            flush=True,
        )
        return
    print(" Dull session starts ".center(80, "="))
    print(
        f"platform {sys.platform} -- Python {platform.python_version()}, "
        f"devdull-{__version__} -- {sys.executable}"
    )
    print(f"rootdir: {coverage.root}")
    print("configfile: resolved by each wrapper")
    print(
        "tools: "
        + ", ".join(
            f"{_display_tool_name(tool.name)}-{tool.version}"
            for tool in capabilities
        )
    )
    print(f"jobs: {jobs}")
    print("scope: full configured wrapper defaults")
    if scope is not None:
        print(f"scan platform: {scope.platform} ({', '.join(sorted(scope.folders))})")
    print(f"report: per-tool JUnit XML -- {coverage.output_dir or coverage.root}")
    count = len(capabilities)
    print(f"collected {count} {'tool' if count == 1 else 'tools'}\n", flush=True)


def _run(
    capabilities: list[Capability],
    args: argparse.Namespace,
    coverage: ProjectCoverage,
    scope: PlatformScan | None,
) -> int:
    session_started = time.perf_counter()
    jobs = min(args.jobs, len(capabilities))
    _print_run_start(capabilities, jobs, coverage, scope, args.pre_commit)
    results: dict[int, tuple[int, _RunStatus, float]] = {}
    pending: dict[Future[tuple[int, _RunStatus, str, str]], tuple[int, float]] = {}
    remaining = iter(range(len(capabilities)))
    stop = False
    with ThreadPoolExecutor(max_workers=jobs) as executor:
        while True:
            while not stop and len(pending) < jobs:
                index = next(remaining, None)
                if index is None:
                    break
                pending[
                    executor.submit(
                        _invoke,
                        capabilities[index],
                        coverage.output_dir,
                        scope,
                        args.pre_commit,
                        getattr(args, "pre_commit_paths", {}).get(
                            capabilities[index].name
                        ),
                    )
                ] = (
                    index,
                    time.perf_counter(),
                )
                if args.pre_commit:
                    print(
                        f"{capabilities[index].name.removeprefix('w')}: ",
                        end="",
                        flush=True,
                    )
            if not pending:
                break
            for future in wait(pending, return_when=FIRST_COMPLETED)[0]:
                index, started = pending.pop(future)
                result = _record_result(
                    index, capabilities[index], future.result(), coverage
                )
                results[index] = (result[0], result[1], time.perf_counter() - started)
                if not args.pre_commit:
                    _show_output(capabilities[index].name, *result[1:])
                if args.pre_commit:
                    _print_precommit_result(
                        result[1],
                        (len(results), len(capabilities)),
                        coverage.labels.get(index, "N/A"),
                        _report_counts(coverage.reports.get(index)),
                        time.perf_counter() - started,
                    )
                if result[1] != _RunStatus.WARNING and _should_stop(
                    args.fail_fast, args.pre_commit, result[0]
                ):
                    stop = True
    return _finish_run(
        capabilities,
        results,
        args,
        coverage,
        time.perf_counter() - session_started,
    )


def _record_result(
    index: int,
    capability: Capability,
    result: tuple[int, _RunStatus, str, str],
    coverage: ProjectCoverage,
) -> tuple[int, _RunStatus, str, str]:
    """Preserve measured coverage and the worker's exit code for warnings."""
    coverage.record(index)
    code, status, stdout, stderr = result
    if not code or capability.mode is not ToolMode.WARNING:
        return result
    if report := coverage.reports.get(index):
        details = stderr.strip() or stdout.strip() or f"{status} (exit {code})"
        try:
            write_warnings(
                report, capability.name, details, fresh=coverage.has_fresh_report(index)
            )
        except (OSError, ValueError) as exc:
            return (
                2,
                _RunStatus.ERROR,
                stdout,
                f"{stderr}\ndevdull-python: cannot write warnings: {exc}\n",
            )
    return code, _RunStatus.WARNING, stdout, stderr


def _print_precommit_result(  # pylint: disable=too-many-arguments,too-many-locals
    status: _RunStatus,
    progress: tuple[int, int],
    coverage: str | None = None,
    report_counts: tuple[int, int, int, int, int, int] | None = None,
    elapsed: float | None = None,
) -> None:
    """Append a compact result to the checker name already on the line."""
    completed, total = progress
    percent = completed * 100 // total
    width = 20
    filled = min(width, percent * width // 100)
    progress_bar = "#" * filled + "-" * (width - filled)
    detail = status.lower()
    summary = f" | Files covered: {coverage}" if coverage else ""
    if elapsed is not None:
        summary += f" | Time: {elapsed:.1f}s"
    if report_counts is not None:
        passed, failed, skipped, errors, warnings, diagnostics = report_counts
        summary += (
            f" | Files: {passed} passed, {failed} failed, "
            f"{skipped} skipped, {errors} errors, {warnings} warnings"
        )
        if diagnostics:
            summary += f" ({diagnostics} diagnostics)"
    print(
        f"{detail} [{percent:3d}%] [{progress_bar}] "
        f"({completed}/{total}){summary}",
        flush=True,
    )


def _report_counts(report: Path | None) -> tuple[int, int, int, int, int, int]:
    """Read per-file outcomes and diagnostic counts from a fresh JUnit report."""
    if report is None or not report.is_file():
        return 0, 0, 0, 0, 0, 0
    try:
        cases = ET.parse(report).getroot().iter("testcase")
        passed = failed = skipped = errors = warnings = diagnostics = 0
        for case in cases:
            if case.find("error") is not None:
                errors += 1
                continue
            if case.find("skipped") is not None:
                skipped += 1
                continue
            failure = case.find("failure")
            if failure is None:
                passed += 1
                warning_output = case.find("system-out")
                warning_count = _warning_count(
                    warning_output.text if warning_output is not None else None
                )
                warnings += warning_count
                continue
            failed += 1
            if not failure.text:
                continue
            try:
                details = json.loads(failure.text)
            except (TypeError, ValueError):
                continue
            if isinstance(details, list):
                diagnostics += len(details)
        return passed, failed, skipped, errors, warnings, diagnostics
    except (OSError, ET.ParseError):
        return 0, 0, 0, 0, 0, 0


def _warning_count(output: str | None) -> int:
    """Count individual warnings stored as JSON after a warning header."""
    if not output or not output.startswith("Warnings:"):
        return 0
    try:
        details = json.loads(output.partition("\n\n")[2])
    except (TypeError, ValueError):
        return 1
    return len(details) if isinstance(details, list) else 1


def _should_stop(fail_fast: bool, pre_commit: bool, code: int) -> bool:
    """Preserve normal fail-fast behavior without stopping pre-commit coverage."""
    return fail_fast and not pre_commit and code not in (0, 1)


def _finish_run(  # pylint: disable=too-many-locals
    capabilities: list[Capability],
    results: dict[int, tuple[int, _RunStatus, float]],
    args: argparse.Namespace,
    coverage: ProjectCoverage | None,
    elapsed: float,
) -> int:
    passed = sum(code == 0 for code, _, _ in results.values())
    failed = sum(
        code == 1 and status != _RunStatus.WARNING
        for code, status, _ in results.values()
    )
    warned = sum(status == _RunStatus.WARNING for _, status, _ in results.values())
    errors = len(results) - passed - failed - warned
    skipped = len(capabilities) - len(results)
    status = 1 if failed else 2 if errors else 0
    if not args.pre_commit:
        _summarize(capabilities, results, coverage)
    summary_markdown = args.summary_markdown
    if summary_markdown is not None:
        try:
            _write_markdown_summary(
                summary_markdown, capabilities, results, status, coverage
            )
        except OSError as exc:
            print(" ERRORS ".center(80, "="), file=sys.stderr)
            print(
                f"devdull-python: cannot write Markdown summary "
                f"{summary_markdown}: {exc}",
                file=sys.stderr,
            )
            status = status or 2
        else:
            print(f"Markdown summary: {summary_markdown.resolve()}")
    totals = ", ".join(
        f"{count} {label}"
        for label, count in (
            ("failed", failed),
            ("passed", passed),
            ("warning" if warned == 1 else "warnings", warned),
            ("skipped", skipped),
            ("error" if errors == 1 else "errors", errors),
        )
        if count
    )
    file_totals = _file_totals(coverage.reports.values()) if coverage else None
    files = (
        f"; Files: {file_totals[0]} passed, {file_totals[1]} failed, "
        f"{file_totals[2]} skipped, {file_totals[3]} errors, "
        f"{file_totals[4]} warnings ({file_totals[5]} diagnostics)"
        if file_totals is not None
        else ""
    )
    print(
        f" {totals} in {elapsed:.2f}s "
        f"({len(capabilities)} tools, exit {status}){files} ".center(80, "=")
    )
    if args.pre_commit:
        print(
            "Pre-commit scans staged files; "
            "full run scans configured defaults."
        )
    return status


def _file_totals(
    reports: Iterable[Path],
) -> tuple[int, int, int, int, int, int]:
    """Aggregate per-file outcomes from all fresh wrapper reports."""
    passed = failed = skipped = errors = warnings = diagnostics = 0
    for report in reports:
        item = _report_counts(report)
        passed += item[0]
        failed += item[1]
        skipped += item[2]
        errors += item[3]
        warnings += item[4]
        diagnostics += item[5]
    return passed, failed, skipped, errors, warnings, diagnostics


def _summarize(
    capabilities: list[Capability],
    results: dict[int, tuple[int, _RunStatus, float]],
    coverage: ProjectCoverage | None,
) -> None:
    print("\n" + " short test summary info [devdull] ".center(80, "="))
    for index, capability in enumerate(capabilities):
        progress = f"[{(index + 1) * 100 // len(capabilities):3d}%]"
        if index in results:
            code, status, elapsed = results[index]
            outcome = f"{status} (exit {code}, {elapsed:.1f} s)"
        else:
            outcome = "SKIPPED (--fail-fast)"
        covered = coverage.labels.get(index, "N/A") if coverage else "N/A"
        print(
            f"{_display_tool_name(capability.name)} {outcome} "
            f"{progress} | Files covered: {covered}"
        )


def _display_tool_name(name: str) -> str:
    """Show backend names while keeping registered wrapper identities internal."""
    return name.removeprefix("w")


def _write_markdown_summary(
    destination: Path,
    capabilities: list[Capability],
    results: dict[int, tuple[int, _RunStatus, float]],
    overall: int,
    coverage: ProjectCoverage | None,
) -> None:
    lines = [
        "# /dev/dull summary",
        "",
        f"Overall exit code: {overall}",
        "",
        "| Tool | Status | Exit code | Time (s) | Files covered |",
        "| --- | --- | ---: | ---: | --- |",
    ]
    for index, capability in enumerate(capabilities):
        name = _display_tool_name(capability.name)
        name = name.replace("\\", "\\\\").replace("|", "\\|")
        name = name.replace("\n", " ").replace("\r", " ")
        if index in results:
            code, status, elapsed = results[index]
            covered = coverage.labels.get(index, "N/A") if coverage else "N/A"
            lines.append(f"| {name} | {status} | {code} | {elapsed:.1f} | {covered} |")
        else:
            lines.append(f"| {name} | NOT RUN | - | - | N/A |")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding=TEXT_ENCODING, dir=destination.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write("\n".join(lines) + "\n")
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
