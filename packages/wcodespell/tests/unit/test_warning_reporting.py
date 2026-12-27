"""Retain per-file native warnings without turning them into spelling failures."""

import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from dev.dull.wcodespell.backend import Audit
from dev.dull.wcodespell.cli import main

pytestmark = pytest.mark.unit


def test_unreadable_source_stays_in_the_partial_inventory(tmp_path, monkeypatch):
    filename = tmp_path / "unreadable.txt"
    audit = Audit()

    def deny_access(*_args):
        raise PermissionError("permission denied")

    monkeypatch.setattr("dev.dull.wcodespell.backend._native_open", deny_access)
    with pytest.raises(ValueError, match="could not read.*permission denied"):
        audit.open_text(None, str(filename))

    assert audit.files == {str(filename.resolve())}
    assert not audit.diagnostics


def test_partial_audit_keeps_completed_clean_file_passing(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    completed = str((tmp_path / "complete.txt").resolve())
    unreadable = str((tmp_path / "unreadable.txt").resolve())

    def checked(arguments, **_kwargs):
        Path(arguments[3]).write_text(
            json.dumps(
                {
                    "files": [completed, unreadable],
                    "completed_files": [completed],
                    "diagnostics": [],
                    "warnings": [],
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(arguments, 2, "", "permission denied")

    monkeypatch.setattr("dev.dull.pytest.pytest.subprocess.run", checked)
    assert main(["."]) == 2

    output = capsys.readouterr().out
    assert f"{completed} PASSED [ 50%]" in output
    assert f"{unreadable} SKIPPED [100%]" in output
    root = ET.parse("TEST-wcodespell.xml").getroot()
    assert root.attrib == {"tests": "3", "failures": "0", "errors": "1", "skipped": "1"}


def test_native_file_warnings_are_visible_in_cli_and_junit(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "good.txt"
    source.write_text("hello world\n")

    def checked(arguments, **_kwargs):
        filename = str(source.resolve())
        Path(arguments[3]).write_text(
            json.dumps(
                {
                    "files": [filename],
                    "completed_files": [filename],
                    "diagnostics": [],
                    "warnings": [
                        {
                            "filename": filename,
                            "code": "codespell-warning",
                            "message": "Dictionary notice for this file",
                            "location": {"row": 1, "column": 1},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(arguments, 0, "", "")

    monkeypatch.setattr("dev.dull.pytest.pytest.subprocess.run", checked)
    assert main([str(source)]) == 0
    root = ET.parse("TEST-wcodespell.xml").getroot()
    assert root.get("tests") == "1"
    assert root.get("failures") == root.get("errors") == "0"
    assert "Dictionary notice for this file" in root.find(".//system-out").text
    output = capsys.readouterr().out
    assert "warnings summary" in output
    assert "codespell-warning" in output
    assert "PASSED" in output
