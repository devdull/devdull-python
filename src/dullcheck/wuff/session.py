"""Describe the actual scan environment and Ruff invocations."""

import os
from pathlib import Path
import platform
import shlex
import subprocess
import sys

from dullcheck.wuff import __version__
from dullcheck.wuff.runner import Scan, ruff_version

SESSION_TITLE = "Wuff session starts"
SESSION_WIDTH = 80
CONFIG_OPTION = "--config"
ISOLATED_OPTION = "--isolated"
REPORT_FORMAT = "JUnit XML"


def print_session(result: Scan, arguments: list[str], output: Path) -> None:
    """Show observed metadata without recreating Ruff's configuration resolver."""
    print(f" {SESSION_TITLE} ".center(SESSION_WIDTH, "="))
    print(
        f"platform {sys.platform} -- Python {platform.python_version()}, "
        f"wuff-{__version__}, {ruff_version() or 'ruff unavailable'} -- {sys.executable}"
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
        print(f"ruff [{command.name}] ({command.elapsed:.1f} s): {format_command(command.arguments)}")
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
