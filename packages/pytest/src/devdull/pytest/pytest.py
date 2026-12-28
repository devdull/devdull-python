"""Render a JUnit case per file, retaining complete raw JSON diagnostics."""

# Subprocess settings intentionally match command-backed wrappers.
# pylint: disable=duplicate-code

import json
import linecache
import os
import platform
import re
import shlex
import subprocess
import sys
import time
import xml.etree.ElementTree as ET  # nosec B405: trusted local diagnostics
from abc import abstractmethod
from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Protocol

from devdull.common.constants import (
    DIAGNOSTIC_CODE,
    DIAGNOSTIC_FILENAME,
    DIAGNOSTIC_LOCATION,
    DIAGNOSTIC_MESSAGE,
    LOCATION_COLUMN,
    LOCATION_ROW,
    TEXT_ENCODING,
)
from devdull.common.pytest import (
    FileOutcome,
    PytestActivity,
    PytestActivityLabels,
    ScanPhase,
)


class ScanResult(Protocol):  # pylint: disable=too-few-public-methods
    """Reporting view of a scanner result."""

    files: list[str]
    diagnostics: list[dict[str, Any]]


@dataclass
class ScanOperation:
    """A timed backend command or in-process operation."""

    phase: str
    description: str
    elapsed: float = 0.0


@dataclass
class FileScanResult:
    """Shared mutable result for tools that report one test per scanned file."""

    files: list[str] = field(default_factory=list)
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)
    completed_files: set[str] = field(default_factory=set)
    operations: list[ScanOperation] = field(default_factory=list)

    @contextmanager
    def operation(self, phase: str, description: str) -> Iterator[None]:
        """Record the actual operation and its elapsed time, even on failure."""
        operation = ScanOperation(phase, description)
        self.operations.append(operation)
        started = time.perf_counter()
        try:
            yield
        finally:
            operation.elapsed = time.perf_counter() - started


@dataclass
class CommandScanResult(FileScanResult):
    """Audit a scan that runs backend subprocesses."""

    def run(
        self,
        command: list[str],
        *,
        phase: str = ScanPhase.JSON,
        env: Mapping[str, str] | None = None,
        cwd: str | Path | None = None,
        input_path: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Run the backend with captured text and retain the command timing."""
        description = (
            subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)
        )
        if cwd is not None:
            description += f" (cwd {cwd})"
        if input_path is not None:
            description += f" (stdin from {input_path})"
        with self.operation(phase, description):
            return subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding=TEXT_ENCODING,
                errors="replace",
                check=False,
                env=env,
                cwd=cwd,
                input=(
                    input_path.read_text(encoding=TEXT_ENCODING) if input_path else None
                ),
            )


def _warnings(result: ScanResult) -> list[dict[str, Any]]:
    """Keep scanner implementations without warning support compatible."""
    warnings: list[dict[str, Any]] = getattr(result, "warnings", [])
    return warnings


def _pending_files(result: ScanResult, files: list[str], error: str | None) -> set[str]:
    return (
        set(files).difference(getattr(result, "completed_files", ()))
        if error
        else set()
    )


class PytestJUnitReport(PytestActivity):
    """Renderer for per-file JUnit output."""

    @classmethod
    @abstractmethod
    def activity_labels(cls) -> PytestActivityLabels:
        """Return the labels required by a concrete tool reporter."""

    COMMAND_NAME = "tool"
    TOOL_NAME = "tool"
    SYNTAX_DIAGNOSTIC_LABEL = "syntax"
    INCOMPLETE_SCAN_MESSAGE = "Scan incomplete due to a tooling error"

    JUNIT_ROOT = "testsuites"
    JUNIT_SUITE = "testsuite"
    JUNIT_CASE = "testcase"
    JUNIT_FAILURE = "failure"
    JUNIT_ERROR = "error"
    JUNIT_SKIPPED = "skipped"
    INVALID_XML_CHARACTERS = re.compile(
        r"[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]"
    )

    @classmethod
    def xml_text(cls, value: str) -> str:
        """Replace XML 1.0-invalid characters without altering source diagnostics."""
        # XML 1.0 cannot represent these characters. Raw diagnostics remain
        # lossless in JSON below, where control characters are escaped.
        return cls.INVALID_XML_CHARACTERS.sub("\ufffd", value)

    @classmethod
    def write_report(
        cls, output: Path, result: ScanResult, error: str | None = None
    ) -> None:
        """Write one JUnit testcase per scanned file."""
        labels = cls.activity_labels()
        grouped = cls.group_diagnostics(result.diagnostics)
        warning_groups = cls.group_diagnostics(_warnings(result))
        files = sorted(set(result.files) | set(grouped) | set(warning_groups))
        pending = _pending_files(result, files, error)
        root = ET.Element(cls.JUNIT_ROOT)
        suite = ET.SubElement(root, cls.JUNIT_SUITE, name=cls.TOOL_NAME)
        for filename in files:
            case = cls._file_case(
                filename,
                grouped[filename],
                incomplete=filename in pending,
                labels=labels,
            )
            if warning_groups[filename]:
                ET.SubElement(case, "system-out").text = cls.xml_text(
                    "Warnings:\n"
                    + "\n".join(
                        cls.format_diagnostic(item) for item in warning_groups[filename]
                    )
                    + "\n\n"
                    + json.dumps(warning_groups[filename], ensure_ascii=True, indent=2)
                )
            suite.append(case)
        if error:
            case = ET.SubElement(
                suite,
                cls.JUNIT_CASE,
                name=labels.tool_error_case_name,
                classname=cls.COMMAND_NAME,
            )
            ET.SubElement(
                case,
                cls.JUNIT_ERROR,
                type=labels.tool_error_type,
                message=cls.xml_text(error),
            ).text = cls.xml_text(error)
        counts = {
            "tests": str(len(suite)),
            "failures": str(
                len(suite.findall(f"{cls.JUNIT_CASE}/{cls.JUNIT_FAILURE}"))
            ),
            "errors": str(len(suite.findall(f"{cls.JUNIT_CASE}/{cls.JUNIT_ERROR}"))),
            "skipped": str(len(suite.findall(f"{cls.JUNIT_CASE}/{cls.JUNIT_SKIPPED}"))),
        }
        root.attrib.update(counts)
        suite.attrib.update(counts)
        ET.indent(root)
        output.parent.mkdir(parents=True, exist_ok=True)
        ET.ElementTree(root).write(output, encoding=TEXT_ENCODING, xml_declaration=True)

    @classmethod
    def group_diagnostics(
        cls, diagnostics: list[dict[str, Any]]
    ) -> dict[str, list[dict[str, Any]]]:
        """Group diagnostics by their resolved source filename."""
        grouped = defaultdict(list)
        for diagnostic in diagnostics:
            grouped[str(Path(diagnostic[DIAGNOSTIC_FILENAME]).resolve())].append(
                diagnostic
            )
        return grouped

    @classmethod
    def format_diagnostic(cls, diagnostic: dict[str, Any]) -> str:
        """Format one diagnostic for terminal output."""
        location = diagnostic[DIAGNOSTIC_LOCATION]
        return (
            f"{diagnostic.get(DIAGNOSTIC_CODE) or cls.SYNTAX_DIAGNOSTIC_LABEL}: "
            f"{diagnostic[DIAGNOSTIC_MESSAGE]} "
            f"({location[LOCATION_ROW]}:{location[LOCATION_COLUMN]})"
        )

    @classmethod
    def format_failure(cls, diagnostic: dict[str, Any]) -> str:
        """Render a finding in the detailed terminal failures section."""
        return cls.format_diagnostic(diagnostic)

    @staticmethod
    def _source_line(diagnostic: dict[str, Any]) -> str:
        """Read the current source line without a trailing newline."""
        filename = diagnostic[DIAGNOSTIC_FILENAME]
        linecache.checkcache(filename)
        return linecache.getline(
            filename, diagnostic[DIAGNOSTIC_LOCATION][LOCATION_ROW]
        ).rstrip("\r\n")

    @classmethod
    def format_short_diagnostic(cls, diagnostic: dict[str, Any]) -> str:
        """Render a finding in the terminal summary."""
        return cls.format_diagnostic(diagnostic)

    @classmethod
    def _file_case(
        cls,
        filename: str,
        violations: list[dict[str, Any]],
        incomplete: bool,
        labels: PytestActivityLabels,
    ) -> ET.Element:
        try:
            display = Path(filename).relative_to(Path.cwd()).as_posix()
        except ValueError:
            display = Path(filename).as_posix()
        case = ET.Element(
            cls.JUNIT_CASE,
            name=cls.xml_text(display),
            classname=cls.TOOL_NAME,
            file=cls.xml_text(display),
        )
        outcome = FileOutcome.from_scan(
            has_findings=bool(violations), incomplete=incomplete
        )
        if outcome is FileOutcome.FAILED:
            lines = [cls.format_diagnostic(d) for d in violations]
            failure = ET.SubElement(
                case,
                cls.JUNIT_FAILURE,
                type=labels.violation_type,
                message=cls.xml_text("\n".join(lines)),
            )
            failure.text = json.dumps(violations, ensure_ascii=True, indent=2)
        elif outcome is FileOutcome.SKIPPED:
            ET.SubElement(case, cls.JUNIT_SKIPPED, message=cls.INCOMPLETE_SCAN_MESSAGE)
        return case


def format_versions(
    wrapper_name: str, wrapper_version: str, tool_name: str, tool_version: str
) -> str:
    """Combine the wrapper and underlying tool versions in one line."""
    return f"{wrapper_name} {wrapper_version} + {tool_name} {tool_version}"


def print_pytest_session(
    reporter: type[PytestJUnitReport],
    wrapper_version: str,
    result: ScanResult,
    paths: list[str],
    config: str | None,
    output: Path,
    *,
    unit: str = "files",
    tool_version: str | None = None,
) -> None:
    """Describe a completed scan and its discovered inputs."""
    # pylint: disable=too-many-arguments,too-many-positional-arguments
    directories = sorted(
        {
            str(Path(filename).parent if unit == "files" else Path(filename))
            for filename in result.files
        }
    )
    print_pytest_start(
        reporter,
        wrapper_version,
        paths,
        config,
        output,
        tool_version=tool_version,
        testpaths=", ".join(directories) or "none (no files discovered)",
    )
    print_pytest_collection(result, unit=unit)


def print_pytest_start(
    reporter: type[PytestJUnitReport],
    wrapper_version: str,
    paths: list[str],
    config: str | None,
    output: Path,
    *,
    tool_version: str | Callable[[], str] | None = None,
    testpaths: str | None = None,
    tool_arguments: str | None = None,
) -> None:
    """Print and flush the known session details before starting a scan."""
    # pylint: disable=too-many-arguments,too-many-positional-arguments
    print(
        f" {reporter.COMMAND_NAME.capitalize()} session starts ".center(80, "="),
        flush=True,
    )
    if callable(tool_version):
        tool_version = tool_version()
    if tool_version is None:
        try:
            tool_version = f"{reporter.TOOL_NAME} {version(reporter.TOOL_NAME)}"
        except PackageNotFoundError:
            tool_version = f"{reporter.TOOL_NAME} unavailable"
    print(
        f"platform {sys.platform} -- Python {platform.python_version()}, "
        f"{reporter.COMMAND_NAME}-{wrapper_version}, {tool_version} -- {sys.executable}"
    )
    print(f"rootdir: {Path.cwd()}")
    print(f"configfile: {config if config else 'not specified (resolved by the tool)'}")
    targets = ", ".join(str(Path(path).resolve()) for path in (paths or ["."]))
    print(f"testpaths: {testpaths if testpaths is not None else targets}")
    displayed_arguments = tool_arguments
    if displayed_arguments is None:
        displayed_arguments = ", ".join(paths) if paths else ". (default)"
    print(
        f"{reporter.TOOL_NAME} {'args' if tool_arguments is not None else 'paths'}: "
        f"{displayed_arguments}"
    )
    print("mode: read-only")
    print(f"report: JUnit XML -- {output.resolve()}", flush=True)


def print_pytest_collection(result: ScanResult, *, unit: str = "files") -> None:
    """Print the number of inputs actually discovered after scanning."""
    print(f"collected {len(set(result.files))} {unit}\n")


def print_command_collection(
    result: FileScanResult, backend: str, *, unit: str = "files"
) -> None:
    """Show discovered paths and the actual timed scan operations."""
    directories = sorted(
        set(result.files)
        if unit == "projects"
        else {str(Path(file).parent) for file in result.files}
    )
    discovered = ", ".join(directories) or "none (no files discovered)"
    print(f"discovered testpaths: {discovered}")
    for operation in result.operations:
        print(
            f"{backend} [{operation.phase}] ({operation.elapsed:.1f} s): "
            f"{operation.description}"
        )
    print_pytest_collection(result, unit=unit)


def _display_path(filename: str) -> str:
    path = Path(filename).resolve()
    try:
        return path.relative_to(Path.cwd()).as_posix()
    except ValueError:
        return path.as_posix()


def print_file_summary(
    reporter: type[PytestJUnitReport],
    result: ScanResult,
    output: Path,
    elapsed: float,
    error: str | None = None,
) -> None:
    """Print pytest-style per-file outcomes and an aggregate summary."""
    grouped = reporter.group_diagnostics(result.diagnostics)
    warning_groups = reporter.group_diagnostics(_warnings(result))
    files = sorted(set(result.files) | set(grouped) | set(warning_groups))
    for index, filename in enumerate(files, start=1):
        status = FileOutcome.from_scan(
            has_findings=bool(grouped[filename]), incomplete=bool(error)
        )
        print(f"{_display_path(filename)} {status} [{index * 100 // len(files):3d}%]")
        for diagnostic in grouped[filename]:
            print(f"  {reporter.format_diagnostic(diagnostic)}")
        for warning in warning_groups[filename]:
            print(f"  WARNING {reporter.format_diagnostic(warning)}")
    if error:
        print(f"{reporter.COMMAND_NAME}: {error}")
    counts = {
        "failed": len(grouped),
        "passed": len(files) - len(grouped) if not error else 0,
        "skipped": len(files) - len(grouped) if error else 0,
        "error": int(bool(error)),
        "warning" if len(_warnings(result)) == 1 else "warnings": len(
            _warnings(result)
        ),
    }
    summary = (
        ", ".join(f"{count} {label}" for label, count in counts.items() if count)
        or "no tests ran"
    )
    print(f"JUnit XML report: {output.resolve()}")
    print(f"{summary} in {elapsed:.2f}s ({len(files)} files)")


def print_pytest_summary(
    reporter: type[PytestJUnitReport],
    result: ScanResult,
    output: Path,
    elapsed: float,
    error: str | None = None,
    *,
    unit: str = "files",
) -> None:
    """Print per-file results and failure details in pytest's terminal style."""
    # pylint: disable=too-many-locals,too-many-arguments
    grouped = reporter.group_diagnostics(result.diagnostics)
    warnings = _warnings(result)
    warning_groups = reporter.group_diagnostics(warnings)
    files = sorted(set(result.files) | set(grouped) | set(warning_groups))
    pending = _pending_files(result, files, error)
    use_colour = sys.stdout.isatty() and "NO_COLOR" not in os.environ

    def styled(text: str, colour: str) -> str:
        return f"\033[{colour}m{text}\033[0m" if use_colour else text

    failed = {filename: grouped[filename] for filename in files if grouped[filename]}
    colours = {
        FileOutcome.FAILED: "31",
        FileOutcome.SKIPPED: "33",
        FileOutcome.PASSED: "32",
    }
    for index, filename in enumerate(files, start=1):
        status = FileOutcome.from_scan(
            has_findings=filename in failed, incomplete=filename in pending
        )
        print(
            f"{filename} {styled(status, colours[status])} "
            f"[{index * 100 // len(files):3d}%]"
        )
    if failed:
        print("\n" + " FAILURES ".center(80, "="))
        for filename, diagnostics in failed.items():
            print(f" {filename} ".center(80, "_"))
            for diagnostic in diagnostics:
                print(f"  {reporter.format_failure(diagnostic)}")
        print(
            "\n" + f" short test summary info [{reporter.TOOL_NAME}] ".center(80, "=")
        )
        failure_label = styled(FileOutcome.FAILED, colours[FileOutcome.FAILED])
        for filename, diagnostics in failed.items():
            print(f"{failure_label} {filename}")
            for diagnostic in diagnostics:
                print(f"  {reporter.format_short_diagnostic(diagnostic)}")
    if warnings:
        _print_warning_summary(reporter, warning_groups, styled("WARNING", "33"))
    if error:
        print("\n" + " ERRORS ".center(80, "="))
        print(styled(f"{reporter.COMMAND_NAME}: {error}", "31"))
    print(f" generated JUnit XML file: {output.resolve()} ".center(80, "-"))
    incomplete = len(pending.difference(failed))
    outcomes = [
        f"{count} {label}"
        for count, label in (
            (len(failed), "failed"),
            (len(files) - len(failed) - incomplete, "passed"),
            (incomplete, "skipped"),
            (int(bool(error)), "error"),
            (len(warnings), "warning" if len(warnings) == 1 else "warnings"),
        )
        if count
    ]
    summary = ", ".join(outcomes) or "no tests ran"
    banner = (
        f" {summary} in {elapsed:.2f}s "
        f"({len(files)} {unit}, {len(result.diagnostics) + len(warnings)} diagnostics) "
    ).center(80, "=")
    print(styled(banner, "31" if failed or error else "33" if warnings else "32"))


def _print_warning_summary(
    reporter: type[PytestJUnitReport],
    grouped: dict[str, list[dict[str, Any]]],
    label: str,
) -> None:
    print("\n" + " warnings summary ".center(80, "="))
    for filename, warnings in sorted(grouped.items()):
        if warnings:
            print(filename)
            for warning in warnings:
                print(f"  {label} {reporter.format_diagnostic(warning)}")


def write_report_safely(
    reporter: type[PytestJUnitReport],
    output: Path,
    result: ScanResult,
    error: str | None = None,
) -> None:
    """Write JUnit output without allowing it to overwrite scanned source."""
    scanned = {str(Path(filename).resolve()) for filename in result.files}
    if str(output.resolve()) in scanned:
        raise ValueError("report destination is a scanned source file")
    reporter.write_report(output, result, error)
