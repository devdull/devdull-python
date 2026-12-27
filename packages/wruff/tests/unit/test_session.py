from pathlib import Path

import pytest

from dev.dull.wruff.runner import CommandRun, Scan
from dev.dull.wruff.session import format_command, print_session


pytestmark = pytest.mark.unit


@pytest.mark.parametrize("arguments,expected_config", [
    ([], "automatic per-file discovery by Ruff"),
    (["--isolated"], "isolated (configuration files ignored)"),
    (["--config", "custom.toml"], "explicit --config: custom.toml (resolved by Ruff)"),
    (["--config=custom.toml", "--config", "lint.ignore=['F841']"],
     "explicit --config: custom.toml; lint.ignore=['F841'] (resolved by Ruff)"),
    (["--config"], "explicit --config: (missing value) (resolved by Ruff)"),
])
def test_session_reports_inputs_without_guessing_configuration(tmp_path, monkeypatch, capsys, arguments, expected_config):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("dev.dull.wruff.session.ruff_version", lambda: "ruff 0.15.1")
    source = str(tmp_path / "folder with spaces" / "good.py")
    commands = [["ruff", "check", "folder with spaces", "--ignore", "F841", "--no-fix", "--show-files"]]
    runs = [
        CommandRun("show files", commands[0], 0.14),
        CommandRun("json", ["ruff", "check", "--output-format", "json"], 0.26),
        CommandRun("full", ["ruff", "check", "--output-format", "full"], 0.04),
    ]
    print_session(Scan(files=[source, source], commands=runs), arguments, Path("reports/TEST-wruff.xml"))
    output = capsys.readouterr().out
    assert "Wruff session starts" in output
    assert "Python " in output
    assert "ruff 0.15.1" in output
    assert f"rootdir: {tmp_path}" in output
    assert f"configfile: {expected_config}" in output
    assert f"testpaths: {Path(source).parent}" in output
    assert f"ruff [show files] (0.1 s): {format_command(commands[0])}" in output
    assert "ruff [json] (0.3 s): ruff check --output-format json" in output
    assert "ruff [full] (0.0 s): ruff check --output-format full" in output
    assert "mode: read-only" in output
    assert f"report: JUnit XML -- {tmp_path / 'reports/TEST-wruff.xml'}" in output
    assert "collected 1 files" in output


def test_session_handles_missing_ruff_and_no_discovered_files(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("dev.dull.wruff.session.ruff_version", lambda: None)
    print_session(Scan(), [], Path("TEST-wruff.xml"))
    output = capsys.readouterr().out
    assert "ruff unavailable" in output
    assert "testpaths: none (no files discovered)" in output
    assert "ruff args: . (Ruff default)" in output
    assert "collected 0 files" in output
