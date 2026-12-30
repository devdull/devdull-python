"""Execute externally installed Ruff without choosing lint policy."""

# Subprocess settings intentionally match the other command-backed wrappers.
# pylint: disable=duplicate-code

import json
import os
import shutil
import subprocess
import time
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devdull.common.constants import (
    DIAGNOSTIC_END_LOCATION,
    DIAGNOSTIC_FILENAME,
    DIAGNOSTIC_LOCATION,
    DIAGNOSTIC_MESSAGE,
    LOCATION_COLUMN,
    LOCATION_ROW,
    TEXT_ENCODING,
)
from devdull.common.discovery import hidden_path_globs
from devdull.common.pytest import ScanPhase
from devdull.pytest import FileScanResult
from devdull.wruff.common.constants import (
    ARGUMENT_SEPARATOR,
    DISCOVERY_OPTION,
    FULL_FORMAT,
    INCOMPATIBLE_OPTIONS,
    INCOMPATIBLE_SHORT_OPTIONS,
    JSON_FORMAT,
    OUTPUT_FILE_OPTION,
    OUTPUT_FILE_SHORT_OPTION,
    OUTPUT_FORMAT_OPTION,
    READ_ONLY_OPTIONS,
    RUFF_CHECK_COMMAND,
    RUFF_EXECUTABLE,
    RUFF_OUTPUT_FILE_ENV,
    VERSION_OPTION,
    VERSION_TIMEOUT_SECONDS,
)


def _discovery_options(options: list[str]) -> tuple[list[str], list[str]]:
    """Remove conflicting modes so discovery can run before reporting rejection."""
    safe, rejected = [], []
    arguments = iter(options)
    for argument in arguments:
        option = argument.partition("=")[0]
        # Recognise short aliases, including bundles (-qw) and attached values
        # (-oreport.json). Argfiles could conceal incompatible execution modes.
        short_mode = (
            argument.startswith("-")
            and not argument.startswith("--")
            and bool(set(argument[1:]) & INCOMPATIBLE_SHORT_OPTIONS)
        )
        if (
            option in INCOMPATIBLE_OPTIONS
            or short_mode
            or argument in {ARGUMENT_SEPARATOR, "-"}
            or argument.startswith("@")
        ):
            rejected.append(argument)
            if (
                option in {OUTPUT_FILE_OPTION, OUTPUT_FORMAT_OPTION}
                and "=" not in argument
            ) or (
                short_mode
                and argument.find(OUTPUT_FILE_SHORT_OPTION) == len(argument) - 1
            ):
                next(arguments, None)
            elif argument == ARGUMENT_SEPARATOR:
                break
        else:
            safe.append(argument)
    return safe, rejected


def validate_options(options: list[str]) -> None:
    """Guard execution modes without parsing Ruff's lint options or values."""
    _, rejected = _discovery_options(options)
    if rejected:
        raise ValueError(
            f"Ruff option conflicts with Wruff reporting: {', '.join(rejected)}"
        )


@dataclass
class CommandRun:
    """Record a Ruff invocation and the time it spent running."""

    name: ScanPhase
    arguments: list[str]
    elapsed: float = 0.0


@dataclass
class Scan(FileScanResult):
    """Retain complete or partial scan results for reporting."""

    console_output: str = ""
    commands: list[CommandRun] = field(default_factory=list)


def ruff_version() -> str | None:
    """Read Ruff's version when available without requiring a working linter."""
    executable = shutil.which(RUFF_EXECUTABLE)
    if executable is None:
        return None
    try:
        result = subprocess.run(
            [executable, VERSION_OPTION],
            capture_output=True,
            text=True,
            encoding=TEXT_ENCODING,
            errors="replace",
            check=True,
            timeout=VERSION_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def _execute(
    executable: str, arguments: list[str], result: Scan, name: ScanPhase
) -> subprocess.CompletedProcess[str]:
    # Ruff's output-file environment setting can otherwise bypass stdout.
    environment = os.environ.copy()
    environment.pop(RUFF_OUTPUT_FILE_ENV, None)
    command = [executable, RUFF_CHECK_COMMAND, *arguments]
    run = CommandRun(name, command)
    result.commands.append(run)
    started = time.perf_counter()
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding=TEXT_ENCODING,
            errors="replace",
            env=environment,
            check=False,
        )
    finally:
        run.elapsed = time.perf_counter() - started


def hidden_exclusion_option(folders: Collection[str]) -> str:
    """Translate the shared hidden-folder policy into Ruff's native globs."""
    names, prefixes = hidden_path_globs("/", folders)
    patterns = ",".join(f"**/{name}" for name in (*names, *prefixes))
    return f"--extend-exclude={patterns}"


def scan(
    paths: list[str], options: list[str], result: Scan, folders: Collection[str]
) -> None:
    """Populate result incrementally so discovered files survive a later error."""
    if any(path == "-" or path.startswith(("-", "@")) for path in paths):
        raise ValueError(
            "Use filesystem paths (prefix names starting with - or @ with ./)."
        )
    executable = shutil.which(RUFF_EXECUTABLE)
    if executable is None:
        raise FileNotFoundError("Ruff was not found on PATH; install Ruff separately.")
    # Explicit read-only flags override even fix=true / fix-only=true in config.
    discovery_options, _ = _discovery_options(options)
    common = [*discovery_options, hidden_exclusion_option(folders), *READ_ONLY_OPTIONS]
    path_arguments = [ARGUMENT_SEPARATOR, *paths] if paths else []
    discovery = _execute(
        executable,
        [*common, DISCOVERY_OPTION, *path_arguments],
        result,
        ScanPhase.SHOW_FILES,
    )
    discovery.check_returncode()
    result.files = list(
        dict.fromkeys(
            str(Path(line).resolve())
            for line in discovery.stdout.splitlines()
            if line
            and Path(line).name.lower() not in {"ruff.toml", ".ruff.toml"}
        )
    )
    validate_options(options)
    checked = _execute(
        executable,
        [*common, OUTPUT_FORMAT_OPTION, JSON_FORMAT, *path_arguments],
        result,
        ScanPhase.JSON,
    )
    if checked.returncode not in (0, 1):
        checked.check_returncode()
    result.diagnostics = _read_diagnostics(checked.stdout)
    if checked.returncode == 1 and not result.diagnostics:
        raise ValueError(checked.stderr.strip() or "Ruff failed without diagnostics.")
    if result.diagnostics:
        result.console_output = _render_diagnostics(
            executable, common, path_arguments, result
        )


def _render_diagnostics(
    executable: str, options: list[str], path_arguments: list[str], result: Scan
) -> str:
    """Let Ruff render source frames and annotations absent from its JSON output."""
    rendered = _execute(
        executable,
        [*options, OUTPUT_FORMAT_OPTION, FULL_FORMAT, *path_arguments],
        result,
        ScanPhase.FULL,
    )
    if rendered.returncode not in (0, 1):
        rendered.check_returncode()
    return rendered.stdout.rstrip()


def _read_diagnostics(stdout: str) -> list[dict[str, Any]]:
    """Validate the fields Wruff consumes while retaining each raw diagnostic."""
    try:
        diagnostics = json.loads(stdout)
        if not isinstance(diagnostics, list):
            raise TypeError("expected an array")
        for item in diagnostics:
            _validate_diagnostic(item)
        return diagnostics
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid Ruff JSON diagnostics: {exc}") from exc


def _validate_diagnostic(item: Any) -> None:
    if not isinstance(item, dict):
        raise TypeError("expected a diagnostic object")
    if not isinstance(item.get(DIAGNOSTIC_FILENAME), str):
        raise TypeError("expected a diagnostic filename")
    if not isinstance(item.get(DIAGNOSTIC_MESSAGE), str):
        raise TypeError("expected a diagnostic message")
    for key in (DIAGNOSTIC_LOCATION, DIAGNOSTIC_END_LOCATION):
        _validate_location(item.get(key), key)


def _validate_location(location: Any, name: str) -> None:
    if not isinstance(location, dict):
        raise TypeError(f"expected {name} object")
    if not all(
        isinstance(location.get(axis), int) for axis in (LOCATION_ROW, LOCATION_COLUMN)
    ):
        raise TypeError(f"expected {name} row and column")
