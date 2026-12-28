"""Use PyMarkdown's public API and normalize its per-file results."""

from importlib.metadata import version
from itertools import pairwise
from pathlib import Path
from typing import Any

from devdull.common.discovery import is_generated_file
from devdull.common.pytest import ScanPhase
from devdull.pytest import FileScanResult
from pymarkdown.api import (
    PyMarkdownApi,
    PyMarkdownApiNoFilesFoundException,
)


def pymarkdown_version() -> str:
    """Return the installed PyMarkdown distribution version."""
    return version("pymarkdownlnt")


def scan(paths: list[str], config: str | None, result: FileScanResult) -> None:
    """Discover and scan Markdown paths using the same API configuration."""
    api = PyMarkdownApi()
    if config:
        api.configuration_file_path(config)
    with result.operation(
        ScanPhase.SHOW_FILES, "PyMarkdownApi.list_path(recurse_if_directory=True)"
    ):
        _discover(api, paths, result)
    with result.operation(
        ScanPhase.LINT, "PyMarkdownApi.scan_path for each selected file"
    ):
        for filename in result.files:
            _scan_file(api, filename, result)
            result.completed_files.add(filename)


def _discover(api: PyMarkdownApi, paths: list[str], result: FileScanResult) -> None:
    for path in paths or ["."]:
        try:
            discovered = api.list_path(path, recurse_if_directory=True)
        except PyMarkdownApiNoFilesFoundException:
            continue
        root = Path(path).absolute()
        for filename in discovered.matching_files:
            candidate = Path(filename).absolute()
            if (
                not is_generated_file(candidate, root)
                and not _is_failure_fixture(candidate, root)
            ):
                result.files.append(str(candidate.resolve()))
    result.files = sorted(set(result.files))


def _is_failure_fixture(path: Path, root: Path) -> bool:
    """Exclude nested tests/failures fixtures unless that directory is explicit."""
    if "failures" not in root.parts[-1:]:
        parts = path.parts
        return ("tests", "failures") in pairwise(parts)
    return False


def _scan_file(api: PyMarkdownApi, filename: str, result: FileScanResult) -> None:
    scanned = api.scan_path(filename)
    failures = [_rule_diagnostic(failure) for failure in scanned.scan_failures]
    failures.extend(_pragma_diagnostic(error) for error in scanned.pragma_errors)
    unique: dict[tuple[str, int, int, str], dict[str, Any]] = {}
    for diagnostic in failures:
        location = diagnostic["location"]
        key = (
            diagnostic["filename"],
            location["row"],
            location["column"],
            diagnostic["code"],
        )
        unique.setdefault(key, diagnostic)
    result.diagnostics.extend(unique.values())
    if scanned.critical_errors:
        raise ValueError("; ".join(scanned.critical_errors))


def _rule_diagnostic(failure: Any) -> dict[str, Any]:
    message = failure.rule_description
    if failure.extra_error_information:
        message = f"{message} ({failure.extra_error_information})"
    return {
        "filename": str(Path(failure.scan_file).resolve()),
        "code": failure.rule_id,
        "message": message,
        "location": {
            "row": failure.line_number,
            "column": failure.column_number,
        },
    }


def _pragma_diagnostic(error: Any) -> dict[str, Any]:
    return {
        "filename": str(Path(error.file_path).resolve()),
        "code": "pragma",
        "message": error.pragma_error,
        "location": {"row": error.line_number, "column": 1},
    }
