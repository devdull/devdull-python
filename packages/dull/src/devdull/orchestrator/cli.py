"""List installed capabilities or run wrappers with their defaults."""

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
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from contextlib import redirect_stdout
from pathlib import Path
from typing import IO, Any, TypedDict

from devdull.common.discovery import (
    PlatformScan,
    add_platform_argument,
    resolve_platform_scan,
)
from devdull.common.tools import Tool
from devdull.orchestrator import __version__
from devdull.orchestrator.coverage import ProjectCoverage
from devdull.orchestrator.discovery import Capability, discover
from devdull.orchestrator.outdated import show_outdated

WORKER_MODULE = "devdull.orchestrator.worker"
VERSION_TIMEOUT_SECONDS = 15
_OUTPUT_LOCK = threading.Lock()


class _ToolVersion(TypedDict):
    name: str
    version: str
    backends: dict[str, str | None]


class _ShowVersions(argparse.Action):  # pylint: disable=too-few-public-methods
    """Print versions before argparse requires a subcommand."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        with redirect_stdout(sys.stderr):
            capabilities = discover()
        print(
            json.dumps(
                {
                    "name": "devdull",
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
    parser.add_argument(
        "--version",
        action=_ShowVersions,
        nargs=0,
        help="Show controller, installed wrapper, and backend versions as JSON.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser(
        "list",
        help="Show installed tools and dependency readiness.",
        allow_abbrev=False,
    )
    output = listing.add_mutually_exclusive_group()
    output.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Include package locations, interpreter and executable paths.",
    )
    output.add_argument(
        "--json", action="store_true", help="Output capability details as JSON."
    )
    outdated = commands.add_parser(
        "outdated", help="Check for allowed backend updates.", allow_abbrev=False
    )
    outdated.add_argument(
        "tools", nargs="*", help="Tool names; default: all installed."
    )
    outdated.add_argument(
        "--json", action="store_true", help="Output backend versions as JSON."
    )
    run = commands.add_parser(
        "run", help="Run available registrations with defaults.", allow_abbrev=False
    )
    run.add_argument(
        "tools",
        nargs="*",
        help="Tool names; default: all installed, sorted by name.",
    )
    run.add_argument(
        "-j",
        "--jobs",
        type=_positive_integer,
        default=os.cpu_count() or 1,
        help="Maximum simultaneous tools (default: CPU count; 1 runs sequentially).",
    )
    run.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop starting tools after a tooling error; findings do not stop the run.",
    )
    run.add_argument(
        "--output-dir",
        type=Path,
        help="Write each tool's JUnit report into this directory.",
    )
    run.add_argument(
        "--summary-markdown",
        type=Path,
        metavar="PATH",
        help="Write the controller summary to a Markdown file.",
    )
    add_platform_argument(run)
    args = parser.parse_args(argv)
    if args.command == "outdated" and args.json:
        with redirect_stdout(sys.stderr):
            capabilities = discover()
    else:
        capabilities = discover()
    if args.command == "list":
        if args.json:
            _print_json(capabilities)
        else:
            _list(capabilities, args.verbose)
        return 0
    try:
        selected = _select(capabilities, args.tools)
        if args.command == "outdated":
            return show_outdated(
                selected,
                lambda capability: _tool_version(capability)["backends"],
                as_json=args.json,
            )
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
    except (OSError, ValueError) as exc:
        print(" ERRORS ".center(80, "="), file=sys.stderr)
        print(f"devdull: {exc}", file=sys.stderr)
        return 2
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
            "report_filename": capability.tool.report_filename
            if capability.tool
            else None,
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
    print(
        f"\n{len(capabilities)} tools: {ready} ready, {len(capabilities) - ready} unavailable"
    )
    for capability in capabilities:
        if capability.problem:
            print(f"  {capability.name}: {capability.problem}")
    if verbose:
        _print_capability_details(capabilities)
    else:
        print("Use 'devdull list --verbose' for package and executable paths.")


def _print_capability_table(capabilities: list[Capability]) -> None:
    rows = [("Tool", "Version", "Status", "Description")]
    rows.extend(
        (
            capability.name,
            capability.version,
            "UNAVAILABLE" if capability.problem else "READY",
            capability.tool.description
            if capability.tool
            else "Registration could not be loaded",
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


def _tool_version(capability: Capability) -> _ToolVersion:
    version = capability.version
    backends: dict[str, str | None] = {}
    problem = capability.problem
    if capability.tool is not None and capability.tool.supports_version:
        try:
            result = subprocess.run(
                _worker_command(capability.tool, "--version"),
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=VERSION_TIMEOUT_SECONDS,
                check=False,
            )
            details = _version_details(result.stdout, capability.name)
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
        print(f"devdull: {capability.name}: {problem}", file=sys.stderr)
    return {
        "name": capability.name,
        "version": version,
        "backends": backends,
    }


def _version_details(output: str, name: str) -> dict[str, Any] | None:
    """Recognize the shared JSON format while allowing legacy version commands."""
    try:
        details = json.loads(output)
    except ValueError:
        return None
    if not isinstance(details, dict) or details.get("name") != name:
        return None
    backends = details.get("backends")
    if not isinstance(details.get("version"), str) or not isinstance(backends, dict):
        return None
    if any(
        value is not None and not isinstance(value, str) for value in backends.values()
    ):
        return None
    return details


def _invoke(
    capability: Capability, output_dir: Path | None, scope: PlatformScan | None
) -> tuple[int, str, str, str]:
    if capability.problem or capability.tool is None:
        return 2, "UNAVAILABLE", "", f"devdull: {capability.name}: {capability.problem}\n"
    try:
        arguments = []
        if output_dir is not None:
            if capability.tool.report_filename is None:
                raise ValueError("No JUnit report filename registered")
            arguments = [
                capability.tool.report_option,
                str(output_dir / capability.tool.report_filename),
            ]
        environment = os.environ.copy()
        if scope is not None and capability.tool.accepts_platform_scope:
            environment.update(scope.worker_environment())
        command = _worker_command(capability.tool, *arguments)
        displayed = (
            subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)
        )
        with _OUTPUT_LOCK:
            print(f"devdull [run {capability.name}]: {displayed}", flush=True)
        with (
            tempfile.TemporaryFile(
                mode="w+t", encoding="utf-8", errors="replace"
            ) as out,
            tempfile.TemporaryFile(
                mode="w+t", encoding="utf-8", errors="replace"
            ) as err,
        ):
            with subprocess.Popen(
                command,
                cwd=Path.cwd(),
                env=environment,
                stdout=subprocess.PIPE,
                stderr=err,
                text=True,
                encoding="utf-8",
                errors="replace",
            ) as process:
                if process.stdout is None:
                    raise OSError("Unable to capture tool output")
                _read_output(capability.name, process.stdout, out)
                code = process.wait()
            out.seek(0)
            err.seek(0)
            stdout, stderr = out.read(), err.read()
    except (OSError, ValueError) as exc:
        return 2, "ERROR", "", f"devdull: {capability.name}: {exc}\n"
    status = "PASSED" if code == 0 else "FAILED" if code == 1 else "ERROR"
    return code, status, stdout, stderr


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


def _show_output(name: str, status: str, stdout: str, stderr: str) -> None:
    with _OUTPUT_LOCK:
        if stdout:
            print("\n" + f" {name} output ".center(80, "="))
            print(stdout, end="" if stdout.endswith("\n") else "\n", flush=True)
        if stderr:
            section = "ERRORS" if status in ("ERROR", "UNAVAILABLE") else "stderr"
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
) -> None:
    print(" Dull session starts ".center(80, "="))
    print(
        f"platform {sys.platform} -- Python {platform.python_version()}, "
        f"devdull-{__version__} -- {sys.executable}"
    )
    print(f"rootdir: {coverage.root}")
    print("configfile: resolved by each wrapper")
    print(f"tools: {', '.join(f'{tool.name}-{tool.version}' for tool in capabilities)}")
    print(f"jobs: {jobs}")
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
    _print_run_start(capabilities, jobs, coverage, scope)
    results: dict[int, tuple[int, str, float]] = {}
    pending: dict[Future[tuple[int, str, str, str]], tuple[int, float]] = {}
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
                        _invoke, capabilities[index], coverage.output_dir, scope
                    )
                ] = (
                    index,
                    time.perf_counter(),
                )
            if not pending:
                break
            for future in wait(pending, return_when=FIRST_COMPLETED)[0]:
                index, started = pending.pop(future)
                result = future.result()
                coverage.record(index)
                results[index] = (result[0], result[1], time.perf_counter() - started)
                _show_output(capabilities[index].name, *result[1:])
                if args.fail_fast and result[0] not in (0, 1):
                    stop = True
    return _finish_run(
        capabilities,
        results,
        args.summary_markdown,
        coverage,
        time.perf_counter() - session_started,
    )


def _finish_run(
    capabilities: list[Capability],
    results: dict[int, tuple[int, str, float]],
    summary_markdown: Path | None,
    coverage: ProjectCoverage | None,
    elapsed: float,
) -> int:
    passed = sum(code == 0 for code, _, _ in results.values())
    failed = sum(code == 1 for code, _, _ in results.values())
    errors = len(results) - passed - failed
    skipped = len(capabilities) - len(results)
    status = 1 if failed else 2 if errors else 0
    _summarize(capabilities, results, coverage)
    if summary_markdown is not None:
        try:
            _write_markdown_summary(
                summary_markdown, capabilities, results, status, coverage
            )
        except OSError as exc:
            print(" ERRORS ".center(80, "="), file=sys.stderr)
            print(
                f"devdull: cannot write Markdown summary {summary_markdown}: {exc}",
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
            ("skipped", skipped),
            ("error" if errors == 1 else "errors", errors),
        )
        if count
    )
    print(
        f" {totals} in {elapsed:.2f}s ({len(capabilities)} tools, exit {status}) ".center(
            80, "="
        )
    )
    return status


def _summarize(
    capabilities: list[Capability],
    results: dict[int, tuple[int, str, float]],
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
        print(f"{capability.name} {outcome} {progress} | Files covered: {covered}")


def _write_markdown_summary(
    destination: Path,
    capabilities: list[Capability],
    results: dict[int, tuple[int, str, float]],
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
        name = capability.name.replace("\\", "\\\\").replace("|", "\\|")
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
            mode="w", encoding="utf-8", dir=destination.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write("\n".join(lines) + "\n")
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
