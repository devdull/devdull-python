"""Tests for reporting."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from devdull.wruff.reporting import WruffJUnitReport
from devdull.wruff.runner import Scan

pytestmark = pytest.mark.unit


def diagnostic(filename: Path, message: str = "a < b & c\x00") -> dict[str, object]:
    """Implement the diagnostic helper."""
    return {
        "filename": str(filename),
        "code": "F821",
        "message": message,
        "location": {"row": 2, "column": 3},
        "end_location": {"row": 2, "column": 9},
        "fix": None,
        "url": "https://example.com/rule",
    }


def test_grouping_and_lossless_raw_diagnostics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test grouping and lossless raw diagnostics."""
    monkeypatch.chdir(tmp_path)
    bad, good = tmp_path / "bad.py", tmp_path / "good.py"
    raw = [diagnostic(bad), diagnostic(bad, "Unicode: café 🐶")]
    output = tmp_path / "nested" / "TEST-wruff.xml"
    WruffJUnitReport.write_report(output, Scan([str(bad), str(good), str(good)], raw))
    root = ET.parse(output).getroot()
    assert root.attrib == {"tests": "2", "failures": "1", "errors": "0", "skipped": "0"}
    cases = root.findall("testsuite/testcase")
    assert [case.attrib["name"] for case in cases] == ["bad.py", "good.py"]
    assert json.loads(cases[0].findtext("failure", "")) == raw
    assert len(cases[1]) == 0


def test_error_skips_unchecked_files(tmp_path: Path) -> None:
    """Test error skips unchecked files."""
    output = tmp_path / "TEST-wruff.xml"
    WruffJUnitReport.write_report(
        output, Scan([str(tmp_path / "good.py")]), "Ruff failed\x01"
    )
    root = ET.parse(output).getroot()
    assert root.attrib == {"tests": "2", "failures": "0", "errors": "1", "skipped": "1"}
    assert root.find(".//skipped") is not None
    error = root.find(".//error")
    assert error is not None
    assert error.get("type") == "WruffError"
    assert root.find('.//testcase[@name="Ruff tooling"]') is not None


def test_empty_scan(tmp_path: Path) -> None:
    """Test empty scan."""
    output = tmp_path / "TEST-wruff.xml"
    WruffJUnitReport.write_report(output, Scan())
    assert ET.parse(output).getroot().get("tests") == "0"
