"""Run terraform fmt in check mode and TFLint without changing source files."""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from devdull.common import TEXT_ENCODING
from devdull.common.pytest import ScanPhase
from devdull.pytest import CommandScanResult, FileScanResult
from devdull.wterraform.discovery import VARIABLE_SUFFIXES, discover, is_source

FORMAT_COMMAND = ("fmt", "-check", "-write=false", "-diff", "-no-color")
LINT_OPTIONS = ("--format=json", "--no-color", "--call-module-type=none")
SOURCE_LOCATION = re.compile(r"\bon .+ line (\d+)")


_VERSION_PREFIXES = {"terraform": "Terraform v", "tflint": "TFLint version "}


def backend_versions() -> dict[str, str | None]:
    """Read both external tool versions without requiring a successful scan."""
    versions: dict[str, str | None] = {}
    for executable, prefix in _VERSION_PREFIXES.items():
        try:
            checked = subprocess.run(
                [executable, "--version"],
                check=True,
                capture_output=True,
                text=True,
                encoding=TEXT_ENCODING,
                errors="replace",
                timeout=5,
                env={**os.environ, "CHECKPOINT_DISABLE": "1"},
            )
            versions[executable] = (
                checked.stdout.strip().splitlines()[0].removeprefix(prefix)
            )
        except (OSError, subprocess.SubprocessError, IndexError):
            versions[executable] = None
    return versions


def tool_versions() -> str:
    """Format the backend versions for scan reports."""
    return " + ".join(
        f"{_VERSION_PREFIXES[name]}{version}" if version else f"{name} unavailable"
        for name, version in backend_versions().items()
    )


def scan(paths: list[str], config: str | None, result: CommandScanResult) -> None:
    """Populate the inventory first so errors cannot erase the file audit."""
    with result.operation(
        ScanPhase.DISCOVERY, "Select Terraform sources and module inputs"
    ):
        files = discover(paths)
    result.files = [str(path) for path in files]
    configuration = str(Path(config).resolve()) if config else None
    if configuration and not Path(configuration).is_file():
        raise FileNotFoundError(f"TFLint configuration not found: {config}")
    for executable in ("terraform", "tflint"):
        if shutil.which(executable) is None:
            raise FileNotFoundError(
                f"Install {executable} and make it available on PATH."
            )
    for path in files:
        if not path.name.endswith(".json"):
            _format(path, result)
    for module in sorted({path.parent for path in files}):
        variables = [
            path
            for path in files
            if path.parent == module and path.name.endswith(VARIABLE_SUFFIXES)
        ]
        for variable_file in [None, *variables]:
            _lint(module, configuration, variable_file, result)
    # Each variable-file scenario can repeat the same module diagnostic.
    result.diagnostics = list(
        {json.dumps(item, sort_keys=True): item for item in result.diagnostics}.values()
    )


def _format(path: Path, result: CommandScanResult) -> None:
    arguments = ["terraform", *FORMAT_COMMAND, str(path)]
    input_path = None
    if path.suffix == ".tfvar":
        arguments[-1] = "-"
        input_path = path
    checked = result.run(arguments, phase=ScanPhase.FORMAT, input_path=input_path)
    if checked.returncode == 0:
        return
    location = SOURCE_LOCATION.search(checked.stderr)
    if checked.returncode == 3:
        code, message = "terraform-fmt", "Formatting differs from terraform fmt."
    elif checked.returncode == 2 and location:
        code, message = "terraform-syntax", "Invalid Terraform syntax."
    else:
        checked.check_returncode()
        return
    details = (checked.stdout + "\n" + checked.stderr).strip()
    result.diagnostics.append(
        {
            "filename": str(path),
            "code": code,
            "message": f"{message}\n{details}".rstrip(),
            "location": {"row": int(location[1]) if location else 1, "column": 1},
            "tool": "terraform fmt",
            "stdout": checked.stdout,
            "stderr": checked.stderr,
        }
    )


def _lint(
    module: Path,
    config: str | None,
    variable_file: Path | None,
    result: CommandScanResult,
) -> None:
    arguments = ["tflint", *LINT_OPTIONS]
    if config:
        arguments.append(f"--config={config}")
    if variable_file:
        arguments.append(f"--var-file={variable_file}")
    checked = result.run(arguments, phase=ScanPhase.LINT, cwd=module)
    if checked.returncode not in (0, 1, 2):
        checked.check_returncode()
    _read_lint(checked, module, result)


def _read_lint(
    checked: subprocess.CompletedProcess[str], module: Path, result: FileScanResult
) -> None:
    try:
        payload = json.loads(checked.stdout)
        if not isinstance(payload, dict) or not all(
            isinstance(payload.get(key), list) for key in ("issues", "errors")
        ):
            raise ValueError("expected issues and errors arrays")
        for issue in payload["issues"]:
            result.diagnostics.append(_diagnostic(module, issue, False))
        for error in payload["errors"]:
            result.diagnostics.append(_diagnostic(module, error, True))
        if checked.returncode and not payload["issues"] and not payload["errors"]:
            raise ValueError("TFLint failed without diagnostics")
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(
            f"Invalid or incomplete TFLint result: {exc}\n"
            f"{checked.stdout}\n{checked.stderr}"
        ) from exc


def _diagnostic(module: Path, item: Any, error: bool) -> dict[str, Any]:
    span = item["range"]
    filename = span["filename"]
    start = span["start"]
    if not isinstance(filename, str) or not isinstance(item["message"], str):
        raise TypeError("expected a source filename and message")
    if not all(isinstance(start[key], int) for key in ("line", "column")):
        raise TypeError("expected a source line and column")
    path = (module / filename).resolve()
    if not is_source(path):
        raise TypeError(f"TFLint error is outside Terraform source: {filename}")
    code = "tflint-error" if error else item["rule"]["name"]
    message = " ".join(filter(None, [item.get("summary"), item["message"]]))
    return {
        "filename": str(path),
        "code": code,
        "message": message,
        "location": {"row": start["line"], "column": start["column"]},
        "tool": "tflint",
        "raw": item,
    }
