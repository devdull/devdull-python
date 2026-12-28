"""Describe the actual scan environment and Ruff invocations."""

import os
import shlex
import subprocess
from pathlib import Path

from devdull.pytest import print_pytest_collection, print_pytest_start
from devdull.wruff import __version__
from devdull.wruff.common.constants import CONFIG_OPTION, ISOLATED_OPTION
from devdull.wruff.reporting import WruffJUnitReport
from devdull.wruff.runner import Scan, ruff_version


def print_start(arguments: list[str], output: Path) -> None:
    """Display the requested Ruff inputs before running the scan."""
    print_pytest_start(
        WruffJUnitReport,
        __version__,
        [],
        _configuration(arguments),
        output,
        tool_version=lambda: ruff_version() or "ruff unavailable",
        testpaths="resolved by Ruff from arguments",
        tool_arguments=format_command(arguments) or ". (Ruff default)",
    )


def print_discovery(result: Scan) -> None:
    """Display the observed files and actual Ruff commands after scanning."""
    directories = sorted({str(Path(filename).parent) for filename in result.files})
    print(
        "discovered testpaths: "
        f"{', '.join(directories) or 'none (no files discovered)'}"
    )
    for command in result.commands:
        print(
            f"ruff [{command.name}] ({command.elapsed:.1f} s): "
            f"{format_command(command.arguments)}"
        )
    print_pytest_collection(result)


def format_command(arguments: list[str]) -> str:
    """Quote command arguments using the host platform's process conventions."""
    if os.name == "nt":
        return subprocess.list2cmdline(arguments)
    return shlex.join(arguments)


def _configuration(arguments: list[str]) -> str:
    mode = "automatic per-file discovery by Ruff"
    if ISOLATED_OPTION in arguments:
        mode = "isolated (configuration files ignored)"
    overrides = []
    for argument, value in zip(arguments, [*arguments[1:], "(missing value)"]):
        if argument == CONFIG_OPTION:
            overrides.append(value)
        elif argument.startswith(CONFIG_OPTION + "="):
            overrides.append(argument.partition("=")[2])
    if overrides:
        return f"explicit --config: {'; '.join(overrides)} (resolved by Ruff)"
    return mode
