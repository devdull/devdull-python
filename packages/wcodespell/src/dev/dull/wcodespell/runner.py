"""Execute the isolated Codespell audit and retain its native inventory."""

import json
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

from codespell_lib._codespell import EX_DATAERR

from dev.dull.pytest import CommandScanResult


def codespell_version() -> str:
    """Return the installed codespell version."""
    return version("codespell")


def scan(paths: list[str], config: str | None, result: CommandScanResult) -> None:
    """Run the observed backend once using the original file and directory inputs."""
    if config and not Path(config).is_file():
        raise FileNotFoundError(f"codespell configuration not found: {config}")
    config_args = (
        ["--toml" if Path(config).suffix.lower() == ".toml" else "--config", config]
        if config
        else []
    )
    targets = paths or ["."]
    if "-" in targets:
        raise ValueError(
            "Standard input is not supported; provide files or directories."
        )
    for target in targets:
        if not Path(target).exists():
            raise FileNotFoundError(f"codespell input not found: {target}")

    with tempfile.TemporaryDirectory(prefix="wcodespell-") as directory:
        report = Path(directory) / "audit.json"
        command = [
            sys.executable,
            "-m",
            "dev.dull.wcodespell.backend",
            str(report),
            *config_args,
            "--",
            *targets,
        ]
        checked = result.run(command)
        if report.is_file():
            audit = json.loads(report.read_text(encoding="utf-8"))
            result.files.extend(audit["files"])
            result.completed_files.update(audit["completed_files"])
            result.diagnostics.extend(audit["diagnostics"])
            result.warnings.extend(audit["warnings"])
        if checked.returncode not in (0, EX_DATAERR):
            checked.check_returncode()
        if not report.is_file() or (
            checked.returncode == EX_DATAERR and not result.diagnostics
        ):
            raise ValueError("Codespell did not return a complete audit.")
