import json
import xml.etree.ElementTree as ET

import pytest

from dev.dull.wruff.reporting import write_report
from dev.dull.wruff.reporting import WruffJUnitReport
from dev.dull.wruff.runner import Scan


pytestmark = pytest.mark.unit


def test_tool_specific_activity_labels_are_concrete():
    labels = WruffJUnitReport.activity_labels()
    assert labels.violation_type == "RuffViolation"
    assert labels.tool_error_type == "WruffError"
    assert labels.tool_error_case_name == "Ruff tooling"
def diagnostic(filename, message="a < b & c\x00"):
    return {
        "filename": str(filename), "code": "F821", "message": message,
        "location": {"row": 2, "column": 3},
        "end_location": {"row": 2, "column": 9},
        "fix": None, "url": "https://example.com/rule",
    }


def test_grouping_and_lossless_raw_diagnostics(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    bad, good = tmp_path / "bad.py", tmp_path / "good.py"
    raw = [diagnostic(bad), diagnostic(bad, "Unicode: café 🐶")]
    output = tmp_path / "nested" / "TEST-wruff.xml"
    write_report(output, Scan([str(bad), str(good), str(good)], raw))
    root = ET.parse(output).getroot()
    assert root.attrib == {"tests": "2", "failures": "1", "errors": "0", "skipped": "0"}
    cases = root.findall("testsuite/testcase")
    assert [case.attrib["name"] for case in cases] == ["bad.py", "good.py"]
    assert json.loads(cases[0].find("failure").text) == raw
    assert len(cases[1]) == 0


def test_error_skips_unchecked_files(tmp_path):
    output = tmp_path / "TEST-wruff.xml"
    write_report(output, Scan([str(tmp_path / "good.py")]), "Ruff failed\x01")
    root = ET.parse(output).getroot()
    assert root.attrib == {"tests": "2", "failures": "0", "errors": "1", "skipped": "1"}
    assert root.find(".//skipped") is not None
    error = root.find(".//error")
    assert error is not None
    assert error.get("type") == "WruffError"
    assert root.find('.//testcase[@name="Ruff tooling"]') is not None


def test_empty_scan(tmp_path):
    output = tmp_path / "TEST-wruff.xml"
    write_report(output, Scan())
    assert ET.parse(output).getroot().get("tests") == "0"
