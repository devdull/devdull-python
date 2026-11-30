"""Use PyMarkdown's public API and normalize its per-file results."""

from importlib.metadata import version
from pathlib import Path
from typing import Any

from pymarkdown.api import (
    PyMarkdownApi,
    PyMarkdownApiNoFilesFoundException,
)

from dev.dull.pytest import FileScanResult


def pymarkdown_version() -> str:
    """Return the installed PyMarkdown distribution version."""
    return version("pymarkdownlnt")


def scan(paths: list[str], config: str | None, result: FileScanResult) -> None:
    """Discover and scan Markdown paths using the same API configuration."""
    api = PyMarkdownApi()
    if config:
        api.configuration_file_path(config)
    failures: set[tuple[str, int, int, str]] = set()
    for path in paths or ["."]:
        try:
            discovered = api.list_path(path, recurse_if_directory=True)
        except PyMarkdownApiNoFilesFoundException:
            continue
        files = [str(Path(filename).resolve()) for filename in discovered.matching_files]
        result.files.extend(files)
        scanned = api.scan_path(path, recurse_if_directory=True)
        for failure in scanned.scan_failures:
            diagnostic = _rule_diagnostic(failure)
            identity = (
                diagnostic["filename"],
                diagnostic["location"]["row"],
                diagnostic["location"]["column"],
                diagnostic["code"],
            )
            if identity not in failures:
                result.diagnostics.append(diagnostic)
                failures.add(identity)
        for pragma_error in scanned.pragma_errors:
            diagnostic = _pragma_diagnostic(pragma_error)
            identity = (
                diagnostic["filename"],
                diagnostic["location"]["row"],
                diagnostic["location"]["column"],
                diagnostic["code"],
            )
            if identity not in failures:
                result.diagnostics.append(diagnostic)
                failures.add(identity)
        if scanned.critical_errors:
            raise ValueError("; ".join(scanned.critical_errors))
    result.files = sorted(set(result.files))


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
