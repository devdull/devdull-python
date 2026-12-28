"""Tests for session."""

from pathlib import Path

import pytest
from devdull.common.pytest import ScanPhase
from devdull.wruff.runner import CommandRun, Scan
from devdull.wruff.session import format_command, print_discovery, print_start

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "arguments,expected_config",
    [
        ([], "automatic per-file discovery by Ruff"),
        (["--isolated"], "isolated (configuration files ignored)"),
        (
            ["--config", "custom.toml"],
            "explicit --config: custom.toml (resolved by Ruff)",
        ),
        (
            ["--config=custom.toml", "--config", "lint.ignore=['F841']"],
            "explicit --config: custom.toml; lint.ignore=['F841'] (resolved by Ruff)",
        ),
        (["--config"], "explicit --config: (missing value) (resolved by Ruff)"),
    ],
)
def test_session_header_reports_inputs_without_guessing_configuration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
    expected_config: str,
) -> None:
    """Test session reports inputs without guessing configuration."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("devdull.wruff.session.ruff_version", lambda: "ruff 0.15.1")
    print_start(arguments, Path("reports/TEST-wruff.xml"))
    output = capsys.readouterr().out
    assert "Wruff session starts" in output
    assert "Python " in output
    assert "ruff 0.15.1" in output
    assert f"rootdir: {tmp_path}" in output
    assert f"configfile: {expected_config}" in output
    assert "testpaths: resolved by Ruff from arguments" in output
    assert "mode: read-only" in output
    assert f"report: JUnit XML -- {tmp_path / 'reports/TEST-wruff.xml'}" in output


def test_discovery_reports_unique_files_and_timed_commands(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Show the discovery and scan operations with their actual arguments."""
    source = str(tmp_path / "folder with spaces" / "good.py")
    commands = [
        "ruff",
        "check",
        "folder with spaces",
        "--ignore",
        "F841",
        "--no-fix",
        "--show-files",
    ]
    runs = [
        CommandRun(ScanPhase.SHOW_FILES, commands, 0.14),
        CommandRun(ScanPhase.JSON, ["ruff", "check", "--output-format", "json"], 0.26),
        CommandRun(ScanPhase.FULL, ["ruff", "check", "--output-format", "full"], 0.04),
    ]
    print_discovery(Scan(files=[source, source], commands=runs))
    output = capsys.readouterr().out
    assert f"discovered testpaths: {Path(source).parent}" in output
    assert f"ruff [show files] (0.1 s): {format_command(commands)}" in output
    assert "ruff [json] (0.3 s): ruff check --output-format json" in output
    assert "ruff [full] (0.0 s): ruff check --output-format full" in output
    assert "collected 1 files" in output


def test_session_handles_missing_ruff_and_no_discovered_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test session handles missing ruff and no discovered files."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("devdull.wruff.session.ruff_version", lambda: None)
    print_start([], Path("TEST-wruff.xml"))
    print_discovery(Scan())
    output = capsys.readouterr().out
    assert "ruff unavailable" in output
    assert "discovered testpaths: none (no files discovered)" in output
    assert "ruff args: . (Ruff default)" in output
    assert "collected 0 files" in output
