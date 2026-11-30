"""Run yamllint in read-only mode and normalize its per-file diagnostics."""

# Other wrappers use the same subprocess settings for text diagnostics.
# pylint: disable=duplicate-code

import re
import shutil
import subprocess
from importlib.metadata import version
from pathlib import Path
from typing import Any

from dev.dull.common.constants import TEXT_ENCODING
from dev.dull.pytest import FileScanResult

YAMLLINT_EXECUTABLE = "yamllint"
DIAGNOSTIC_LINE = re.compile(
    r"^(?P<filename>.+):(?P<line>\d+):(?P<column>\d+): "
    r"\[(?P<level>error|warning)\] (?P<message>.+) "
    r"\((?P<rule>[^()]*)\)$"
)


def yamllint_version() -> str:
    """Return the installed yamllint distribution version."""
    return version(YAMLLINT_EXECUTABLE)


def scan(paths: list[str], config: str | None, result: FileScanResult) -> None:
    """Discover configured YAML files, then lint each one separately."""
    executable = shutil.which(YAMLLINT_EXECUTABLE)
    if executable is None:
        raise FileNotFoundError("yamllint was not found on PATH.")
    targets = paths or ["."]
    config_arguments = ["-c", config] if config else []
    listed = _run(
        [executable, "--list-files", *config_arguments, *targets],
    )
    if listed.returncode != 0:
        raise _tool_error(listed)
    files = sorted({str(Path(line).resolve()) for line in listed.stdout.splitlines() if line})
    result.files.extend(files)
    for filename in files:
        checked = _run(
            [executable, "--format", "parsable", *config_arguments, filename]
        )
        if checked.returncode not in (0, 1):
            raise _tool_error(checked)
        diagnostics = [_parse_diagnostic(line) for line in checked.stdout.splitlines()]
        if checked.returncode == 1 and not diagnostics:
            raise ValueError(
                f"yamllint returned status 1 without diagnostics for {filename}"
            )
        result.diagnostics.extend(diagnostics)


def _run(arguments: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        arguments,
        capture_output=True,
        text=True,
        encoding=TEXT_ENCODING,
        errors="replace",
        check=False,
    )


def _parse_diagnostic(line: str) -> dict[str, Any]:
    match = DIAGNOSTIC_LINE.fullmatch(line)
    if match is None:
        raise ValueError(f"Unrecognized yamllint diagnostic: {line}")
    return {
        "filename": str(Path(match["filename"]).resolve()),
        "code": match["rule"],
        "message": f"[{match['level']}] {match['message']}",
        "location": {
            "row": int(match["line"]),
            "column": int(match["column"]),
        },
    }


def _tool_error(result: subprocess.CompletedProcess[str]) -> subprocess.CalledProcessError:
    return subprocess.CalledProcessError(
        result.returncode,
        result.args,
        output=result.stdout,
        stderr=result.stderr,
    )
