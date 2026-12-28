"""Invoke mypy's audit backend and normalize its native JSON records."""

import json
import subprocess
import sys
import tempfile
from collections.abc import Collection
from importlib.metadata import version
from pathlib import Path

from devdull.common.pytest import ScanPhase
from devdull.pytest import CommandScanResult


def mypy_version() -> str:
    """Return the installed mypy version."""
    return version("mypy")


def scan(
    paths: list[str],
    options: list[str],
    result: CommandScanResult,
    folders: Collection[str],
) -> None:
    """Run a single mypy analysis with an audit of clean and failing files."""
    with tempfile.TemporaryDirectory(prefix="wmypy-") as directory:
        report = Path(directory) / "audit.json"
        checked = result.run(
            [
                sys.executable,
                "-B",
                "-m",
                "devdull.wmypy.backend",
                str(report),
                json.dumps(sorted(folders)),
                *options,
                "--",
                *paths,
            ],
            phase=ScanPhase.TYPE_CHECK,
        )
        _collect(checked, report, result)


def _collect(
    checked: subprocess.CompletedProcess[str], report: Path, result: CommandScanResult
) -> None:
    detail = (checked.stderr or checked.stdout).strip()
    if not report.is_file():
        raise ValueError(
            f"mypy produced no audit (exit {checked.returncode}). {detail}".rstrip()
        )
    audit = json.loads(report.read_text(encoding="utf-8"))
    result.files.extend(audit["files"])
    result.completed_files.update(audit["completed"])
    for message in audit["messages"]:
        record = {
            "filename": message["file"],
            "code": message["code"] or message["severity"],
            "message": message["message"],
            "location": {
                "row": max(1, message["line"]),
                "column": max(1, message["column"] + 1),
            },
            "help": message["hint"],
        }
        (
            result.diagnostics if message["severity"] == "error" else result.warnings
        ).append(record)
    if checked.returncode not in (0, 1):
        detail = detail or "\n".join(audit["errors"])
        raise ValueError(
            f"mypy could not complete (exit {checked.returncode}). {detail}".rstrip()
        )
    if detail:
        print(detail, file=sys.stderr)
