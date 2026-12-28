"""JSON version output shared by the /dev/dull wrappers."""

import json
import subprocess
import sys
from collections.abc import Callable
from importlib.metadata import PackageNotFoundError
from typing import TypedDict

from devdull.common.constants import TEXT_ENCODING


class ToolVersion(TypedDict):
    """Version JSON exchanged by wrappers and the controller."""

    name: str
    version: str
    backends: dict[str, str | None]


def parse_tool_version(output: str, name: str) -> ToolVersion | None:
    """Read version details from a wrapper that uses the shared JSON format."""
    try:
        details: object = json.loads(output)
    except ValueError:
        return None
    if not isinstance(details, dict) or details.get("name") != name:
        return None
    version = details.get("version")
    backends = details.get("backends")
    if not isinstance(version, str) or not isinstance(backends, dict):
        return None
    versions: dict[str, str | None] = {}
    for backend, value in backends.items():
        if not isinstance(backend, str) or (
            value is not None and not isinstance(value, str)
        ):
            return None
        versions[backend] = value
    return ToolVersion(name=name, version=version, backends=versions)


def executable_version(executable: str, *, label: str | None = None) -> str | None:
    """Read the version of the executable resolved through the same PATH as scans."""
    try:
        result = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            encoding=TEXT_ENCODING,
            errors="replace",
            timeout=5,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    output = (result.stdout.strip() or result.stderr.strip()).splitlines()
    if not output:
        return None
    return output[0].removeprefix(f"{label or executable} ").strip() or None


def print_version(
    name: str,
    version: str,
    backends: dict[str, str | None],
) -> int:
    """Print the wrapper version and its backend versions, then return the status."""
    print(json.dumps(ToolVersion(name=name, version=version, backends=backends)))
    return 0


def print_package_version(
    name: str, version: str, backend: str, get_version: Callable[[], str]
) -> int:
    """Report a wrapper version even if its backend package is missing."""
    try:
        installed = get_version()
    except PackageNotFoundError:
        print_version(name, version, {backend: None})
        print(f"{name}: Missing distribution: {backend}", file=sys.stderr)
        return 2
    return print_version(name, version, {backend: installed})
