"""Verify the custom checker sample's scan and exit-code contract."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from devdull.pytest import FileScanResult
from devdull.wlineend.cli import main
from devdull.wlineend.runner import scan


def test_scan_records_clean_files_and_findings(tmp_path: Path) -> None:
    """Test scan records clean files and findings."""
    good = tmp_path / "good.txt"
    bad = tmp_path / "bad.txt"
    hidden = tmp_path / ".hidden.txt"
    good.write_text("ready\n", encoding="utf-8")
    bad.write_text("missing newline", encoding="utf-8")
    hidden.write_text("ignored", encoding="utf-8")
    result = FileScanResult()

    scan(tmp_path, result)

    assert result.files == [str(bad.resolve()), str(good.resolve())]
    assert result.completed_files == set(result.files)
    assert result.diagnostics == [
        {
            "filename": str(bad.resolve()),
            "code": "LINEEND001",
            "message": "Add a newline at the end of the file",
            "location": {"row": 1, "column": 16},
        }
    ]
    assert bad.read_text(encoding="utf-8") == "missing newline"


def test_scan_stops_on_invalid_utf8_after_preserving_inventory(tmp_path: Path) -> None:
    """Test scan stops on invalid utf8 after preserving inventory."""
    invalid = tmp_path / "a-invalid.txt"
    invalid.write_bytes(b"\xff")
    result = FileScanResult()

    try:
        scan(tmp_path, result)
    except ValueError as exc:
        assert "expected UTF-8 text" in str(exc)
    else:
        raise AssertionError("invalid UTF-8 should fail the scan")

    assert result.files == [str(invalid.resolve())]
    assert not result.completed_files


def test_main_writes_one_case_per_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test main writes one case per file."""
    (tmp_path / "good.txt").write_text("ready\n", encoding="utf-8")
    (tmp_path / "bad.txt").write_text("missing newline", encoding="utf-8")
    output = tmp_path / "results" / "TEST-wlineend.xml"
    monkeypatch.chdir(tmp_path)

    assert main(["--output", str(output)]) == 1

    root = ET.parse(output).getroot()
    assert root.get("tests") == "2"
    assert root.get("failures") == "1"
    assert "FAILED" in capsys.readouterr().out
