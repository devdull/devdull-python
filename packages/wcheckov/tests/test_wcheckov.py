"""Verify Checkov source coverage and the Wcheckov reporting boundary."""

import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import pytest
from devdull.wcheckov.cli import main


@pytest.mark.unit
def test_missing_checkov_preserves_discovered_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test missing checkov preserves discovered files."""
    source = tmp_path / "main.tf"
    source.write_text("locals { enabled = true }\n", encoding="utf-8")
    monkeypatch.setattr("devdull.wcheckov.runner.shutil.which", lambda _: None)
    report = tmp_path / "report.xml"

    assert main(["-o", str(report), str(tmp_path)]) == 2

    output = capsys.readouterr().out
    assert f"{source.resolve()} SKIPPED [100%]" in output
    assert "ERRORS" in output
    assert ET.parse(report).getroot().attrib == {
        "tests": "2",
        "failures": "0",
        "errors": "1",
        "skipped": "1",
    }


@pytest.mark.integration
@pytest.mark.skipif(
    shutil.which("checkov") is None, reason="Checkov executable unavailable"
)
def test_real_checkov_reports_every_file_and_parse_error(tmp_path: Path) -> None:
    """Test real checkov reports every file and parse error."""
    passing = tmp_path / "passing.tf"
    passing.write_text("locals { enabled = true }\n", encoding="utf-8")
    public = tmp_path / "public.tf"
    public.write_text(
        'resource "aws_security_group" "example" {\n'
        "  ingress {\n"
        "    from_port   = 22\n"
        "    to_port     = 22\n"
        '    protocol    = "tcp"\n'
        '    cidr_blocks = ["0.0.0.0/0"]\n'
        "  }\n"
        "}\n",
        encoding="utf-8",
    )
    malformed = tmp_path / "malformed.tf"
    malformed.write_text("locals {\n", encoding="utf-8")
    hidden = tmp_path / ".terraform"
    hidden.mkdir()
    (hidden / "ignored.tf").write_bytes(malformed.read_bytes())
    report = tmp_path / "report.xml"
    before = {path: path.read_bytes() for path in tmp_path.rglob("*.tf")}

    clean = subprocess.run(
        ["wcheckov", "-o", str(report), str(passing)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert clean.returncode == 0, clean.stderr + clean.stdout
    assert f"{passing.resolve()} PASSED [100%]" in clean.stdout

    mixed = subprocess.run(
        ["wcheckov", "--check", "CKV_AWS_24", "-o", str(report), str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert mixed.returncode == 1, mixed.stderr + mixed.stdout
    assert "checkov [json]" in mixed.stdout
    assert "collected 3 files" in mixed.stdout
    assert f"{malformed.resolve()} FAILED [ 33%]" in mixed.stdout
    assert f"{passing.resolve()} PASSED [ 66%]" in mixed.stdout
    assert f"{public.resolve()} FAILED [100%]" in mixed.stdout
    assert 'cidr_blocks = ["0.0.0.0/0"]' in mixed.stdout
    root = ET.parse(report).getroot()
    assert root.attrib == {
        "tests": "3",
        "failures": "2",
        "errors": "0",
        "skipped": "0",
    }
    failures = []
    for failure in root.findall(".//failure"):
        assert failure.text is not None
        failures.append(json.loads(failure.text))
    assert [[finding["code"] for finding in file] for file in failures] == [
        ["terraform-syntax"],
        ["CKV_AWS_24"],
    ]
    assert {path: path.read_bytes() for path in before} == before


@pytest.mark.integration
def test_required_tools_are_available(
    check_tool_requirements: Callable[[str], None],
) -> None:
    """Test required tools are available."""
    check_tool_requirements("wcheckov")
