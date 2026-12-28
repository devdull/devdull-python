"""Execute Pylint and normalize its file inventory and messages."""

import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Collection
from importlib.metadata import version
from pathlib import Path

from devdull.pytest import CommandScanResult

PYLINT_EXCLUDED_PATH_ENV = "DEVDULL_PYLINT_EXCLUDED_PATH"


def pylint_version() -> str:
    """Identify Pylint in the wrapper's Python environment."""
    return version("pylint")


def tool_version() -> str:
    """Format the Pylint version for scan reports."""
    return f"pylint {pylint_version()}"


def scan(
    paths: list[str],
    options: list[str],
    result: CommandScanResult,
    folders: Collection[str],
) -> None:
    """Run one recursive scan using Pylint's configured source roots and ignores."""
    targets = [str(Path(path).resolve()) for path in paths or ["."]]
    allowed = "|".join(re.escape(name) for name in sorted(folders))
    excluded_path = (
        rf"(?:.*[/\\])?(?:(?!(?:{allowed})(?:[/\\]|$))\.[^/\\]*"
        r"|venv|env|build|dist)(?:[/\\]|$)"
    )
    with tempfile.TemporaryDirectory(prefix="wpylint-") as directory:
        report = Path(directory) / "audit.json"
        command = [
            sys.executable,
            "-m",
            "devdull.wpylint.backend",
            str(report),
            "--recursive=y",
            "--persistent=n",
            "--reports=n",
            "--score=n",
            *options,
            "--",
            *targets,
        ]
        checked = result.run(
            command,
            env={
                **os.environ,
                "PYLINTHOME": directory,
                PYLINT_EXCLUDED_PATH_ENV: excluded_path,
            },
        )
        _collect(checked, report, result)


def _collect(
    checked: subprocess.CompletedProcess[str], report: Path, result: CommandScanResult
) -> None:
    detail = (checked.stderr or checked.stdout).strip()
    if not report.is_file():
        raise ValueError(
            f"Pylint produced no report (exit {checked.returncode}). {detail}".rstrip()
        )
    audit = json.loads(report.read_text(encoding="utf-8"))
    result.files.extend(audit["files"])
    inventory = set(result.files)
    errors = []
    for message in audit["messages"]:
        filename = str(Path(message["absolutePath"]).resolve())
        code = message["messageId"]
        if message["type"] == "fatal" or filename not in inventory:
            errors.append(f"{code}: {message['message']}")
            continue
        # SyntaxError offsets are one-based. Pylint's AST and tokenizer
        # offsets are zero-based.
        parser_error = code == "E0001" and message["message"].startswith(
            "Parsing failed:"
        )
        column = max(1, message["column"]) if parser_error else message["column"] + 1
        record = {
            "filename": filename,
            "code": code,
            "message": f"{message['symbol']}: {message['message']}",
            "location": {"row": message["line"], "column": column},
            "pylint": message,
            "help": audit["descriptions"].get(code),
        }
        (result.warnings if message["type"] == "info" else result.diagnostics).append(
            record
        )
    result.diagnostics.sort(
        key=lambda finding: (
            finding["filename"],
            finding["location"]["row"],
            finding["location"]["column"],
            finding["code"],
        )
    )
    # Pylint's bitmask uses 1 for fatal failures and 32 for usage errors.
    if errors or checked.returncode not in range(32) or checked.returncode & 1:
        details = "\n".join(errors) or detail
        raise ValueError(
            f"Pylint could not complete (exit {checked.returncode}). {details}".rstrip()
        )
