"""Describe the actual scan environment and Ruff invocations."""

import os
import platform
import shlex
import subprocess
import sys
from pathlib import Path

from dev.dull.pytest import print_pytest_start
from dev.dull.wruff import __version__
from dev.dull.wruff.common.constants import (
    CONFIG_OPTION,
    ISOLATED_OPTION,
    REPORT_FORMAT,
    SESSION_TITLE,
    TERMINAL_WIDTH,
)
from dev.dull.wruff.runner import Scan, ruff_version
from dev.dull.wruff.reporting import WruffJUnitReport


def print_start(arguments: list[str], output: Path) -> None:
    """Display the requested Ruff inputs before running the scan."""
    print_pytest_start(
        WruffJUnitReport, __version__, [], _configuration(arguments), output,
        tool_version=lambda: ruff_version() or "ruff unavailable",
        testpaths="resolved by Ruff from arguments",
        tool_arguments=format_command(arguments) or ". (Ruff default)",
    )


def print_discovery(result: Scan) -> None:
    """Display the observed files and actual Ruff commands after scanning."""
    directories = sorted({str(Path(filename).parent) for filename in result.files})
    print(f"discovered testpaths: {', '.join(directories) or 'none (no files discovered)'}")
    for command in result.commands:
        print(
            f"ruff [{command.name}] ({command.elapsed:.1f} s): {format_command(command.arguments)}"
        )
    print(f"collected {len(set(result.files))} files\n")


def print_session(result: Scan, arguments: list[str], output: Path) -> None:
    """Show observed metadata without recreating Ruff's configuration resolver."""
    print(f" {SESSION_TITLE} ".center(TERMINAL_WIDTH, "="))
    print(
        f"platform {sys.platform} -- Python {platform.python_version()}, "
        f"wruff-{__version__}, {ruff_version() or 'ruff unavailable'} -- {sys.executable}"
    )
    directories = sorted({str(Path(filename).parent) for filename in result.files})
    metadata = {
        "rootdir": str(Path.cwd()),
        "configfile": _configuration(arguments),
        "testpaths": ", ".join(directories) or "none (no files discovered)",
        "ruff args": format_command(arguments) or ". (Ruff default)",
        "mode": "read-only",
        "report": f"{REPORT_FORMAT} -- {output.resolve()}",
    }
    for name, value in metadata.items():
        print(f"{name}: {value}")
    for command in result.commands:
        print(
            f"ruff [{command.name}] ({command.elapsed:.1f} s): {format_command(command.arguments)}"
        )
    print(f"collected {len(set(result.files))} files\n")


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
