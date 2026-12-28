"""Discover TOML files and collect native syntax diagnostics."""

# Wrapper backends intentionally follow the same safe recursive discovery.
# pylint: disable=duplicate-code

import json
import os
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path
from typing import Any

from devdull.common.constants import TEXT_ENCODING
from devdull.common.discovery import is_generated_directory
from devdull.common.pytest import ScanPhase
from devdull.pytest import CommandScanResult


def tomllint_version() -> str:
    """Return the version of the tomllint package used by the backend."""
    return version("tomllint")


def _walk_error(error: OSError) -> None:
    raise error


def _discover(paths: list[str], folders: frozenset[str]) -> list[str]:
    found: set[str] = set()
    for argument in paths or ["."]:
        path = Path(argument).resolve()
        if path.is_file() and path.suffix.lower() == ".toml":
            found.add(str(path))
        elif path.is_dir():
            for directory, children, files in os.walk(path, onerror=_walk_error):
                parent = Path(directory)
                children[:] = [
                    name
                    for name in children
                    if (not name.startswith(".") or name in folders)
                    and name not in ("node_modules", "__pycache__", "site-packages")
                    and not is_generated_directory(parent / name)
                ]
                found.update(
                    str((parent / name).resolve())
                    for name in files
                    if Path(name).suffix.lower() == ".toml"
                    and (parent / name).is_file()
                )
        else:
            raise ValueError(
                f"TOML file or directory not found or unsupported: {argument}"
            )
    return sorted(found)


def scan(paths: list[str], folders: frozenset[str], result: CommandScanResult) -> None:
    """Check the complete TOML inventory in a single backend process."""
    with result.operation(
        ScanPhase.DISCOVER, "Find .toml files in the requested paths"
    ):
        result.files.extend(_discover(paths, folders))
    if not result.files:
        return

    with tempfile.TemporaryDirectory(prefix="wtomllint-") as directory:
        inventory = Path(directory) / "files.json"
        inventory.write_text(json.dumps(result.files), encoding=TEXT_ENCODING)
        checked = result.run(
            [sys.executable, "-m", "devdull.wtomllint.backend", str(inventory)],
            phase=ScanPhase.CHECK,
        )
    if checked.returncode:
        details = (checked.stderr or checked.stdout).strip()
        raise ValueError(
            f"tomllint exited with status {checked.returncode}. {details}".rstrip()
        )
    records: list[dict[str, Any]] = json.loads(checked.stdout)
    _collect(records, result)


def _collect(records: list[dict[str, Any]], result: CommandScanResult) -> None:
    if [record["filename"] for record in records] != result.files:
        raise ValueError(
            "tomllint returned results that do not match the file inventory."
        )
    errors = []
    for record in records:
        filename = record["filename"]
        if details := record.get("error"):
            errors.append(f"{filename}: {details}")
            continue
        result.completed_files.add(filename)
        if message := record.get("message"):
            result.diagnostics.append(
                {
                    "filename": filename,
                    "code": "toml-syntax",
                    "message": message,
                    "location": {
                        "row": record.get("row"),
                        "column": record.get("column"),
                    },
                }
            )
    if errors:
        raise ValueError("\n".join(errors))
