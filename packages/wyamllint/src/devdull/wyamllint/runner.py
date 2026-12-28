"""Run yamllint in read-only mode and normalize its per-file diagnostics."""

# Other wrappers use the same subprocess settings for text diagnostics.
# pylint: disable=duplicate-code

import json
import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path
from typing import Any

from devdull.common.discovery import is_generated_file
from devdull.common.pytest import ScanPhase
from devdull.common.versions import executable_version
from devdull.pytest import CommandScanResult

YAMLLINT_EXECUTABLE = "yamllint"
DIAGNOSTIC_LINE = re.compile(
    r"^(?P<filename>.+):(?P<line>\d+):(?P<column>\d+): "
    r"\[(?P<level>error|warning)\] (?P<message>.+) "
    r"\((?P<rule>[^()]*)\)$"
)


def yamllint_version() -> str | None:
    """Return the version of the executable used for scans."""
    return executable_version(YAMLLINT_EXECUTABLE)


def scan(
    paths: list[str], config_arguments: list[str], result: CommandScanResult
) -> None:
    """Discover configured YAML files, then lint each one separately."""
    executable = shutil.which(YAMLLINT_EXECUTABLE)
    if executable is None:
        raise FileNotFoundError("yamllint was not found on PATH.")
    targets = paths or ["."]
    files = _list_files(executable, config_arguments, targets, result)
    result.files.extend(files)
    for filename in files:
        checked = result.run(
            [executable, "--format", "parsable", *config_arguments, filename],
            phase=ScanPhase.LINT,
        )
        if checked.returncode not in (0, 1):
            raise _tool_error(checked)
        diagnostics = [_parse_diagnostic(line) for line in checked.stdout.splitlines()]
        if checked.returncode == 1 and not diagnostics:
            raise ValueError(
                f"yamllint returned status 1 without diagnostics for {filename}"
            )
        for diagnostic in diagnostics:
            bucket = (
                result.warnings
                if diagnostic["severity"] == "warning"
                else result.diagnostics
            )
            bucket.append(diagnostic)
        result.completed_files.add(filename)


def resolve_config(config: str | None) -> tuple[str | None, list[str]]:
    """Use an explicit config or the nearest project with yamllint settings."""
    if config:
        return config, ["-c", config]
    directory = Path.cwd()
    for parent in (directory, *directory.parents):
        project = parent / "pyproject.toml"
        if project.is_file():
            with project.open("rb") as stream:
                tools = tomllib.load(stream).get("tool", {})
            if isinstance(tools, dict) and "yamllint" in tools:
                settings = tools["yamllint"]
                if not isinstance(settings, dict):
                    raise ValueError(
                        f"{project}: tool.yamllint must be a table."
                    )
                return f"{project} [tool.yamllint]", ["-d", json.dumps(settings)]
        if (parent / ".git").exists():
            break
    return None, []


def _list_files(
    executable: str,
    config_arguments: list[str],
    targets: list[str],
    result: CommandScanResult,
) -> list[str]:
    listed = result.run(
        [executable, "--list-files", *config_arguments, *targets],
        phase=ScanPhase.SHOW_FILES,
    )
    if listed.returncode != 0:
        raise _tool_error(listed)
    roots = [Path(os.path.abspath(target)) for target in targets]
    selected = set()
    for line in filter(None, listed.stdout.splitlines()):
        path = Path(os.path.abspath(line))
        if any(
            path.is_relative_to(root) and not is_generated_file(path, root)
            for root in roots
        ):
            selected.add(str(path.resolve()))
    return sorted(selected)


def _parse_diagnostic(line: str) -> dict[str, Any]:
    match = DIAGNOSTIC_LINE.fullmatch(line)
    if match is None:
        raise ValueError(f"Unrecognized yamllint diagnostic: {line}")
    return {
        "filename": str(Path(match["filename"]).resolve()),
        "code": match["rule"],
        "severity": match["level"],
        "message": f"[{match['level']}] {match['message']}",
        "location": {
            "row": int(match["line"]),
            "column": int(match["column"]),
        },
    }


def _tool_error(
    result: subprocess.CompletedProcess[str],
) -> subprocess.CalledProcessError:
    return subprocess.CalledProcessError(
        result.returncode,
        result.args,
        output=result.stdout,
        stderr=result.stderr,
    )
