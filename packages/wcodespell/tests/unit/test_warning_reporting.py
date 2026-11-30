"""Retain per-file native warnings without turning them into spelling failures."""

import os
import subprocess
import xml.etree.ElementTree as ET

import pytest
from dev.dull.wcodespell.cli import main

pytestmark = pytest.mark.unit


def test_native_file_warnings_are_visible_in_cli_and_junit(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "good.txt"
    source.write_text("hello world\n")
    monkeypatch.setattr(
        "dev.dull.wcodespell.runner.shutil.which", lambda _: "codespell"
    )

    def checked(arguments, **_kwargs):
        warning = (
            "Dictionary notice for this file" if arguments[-1] != os.devnull else ""
        )
        return subprocess.CompletedProcess(arguments, 0, "", warning)

    monkeypatch.setattr("dev.dull.wcodespell.runner.subprocess.run", checked)
    assert main([str(source)]) == 0
    root = ET.parse("TEST-wcodespell.xml").getroot()
    assert root.get("tests") == "1"
    assert root.get("failures") == root.get("errors") == "0"
    assert "Dictionary notice for this file" in root.find(".//system-out").text
    output = capsys.readouterr().out
    assert "warnings summary" in output
    assert "codespell-warning" in output
    assert "PASSED" in output
