import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from dev.dull.wysentry.cli import main


pytestmark = pytest.mark.unit


@pytest.fixture
def audit_response(monkeypatch):
    calls = []

    def install(report, status=0, stderr=""):
        def run(arguments, **_kwargs):
            calls.append(arguments)
            output = Path(arguments[arguments.index("--output") + 1])
            if report is not None:
                output.write_text(json.dumps(report))
            return subprocess.CompletedProcess(
                arguments, status, stdout="", stderr=stderr
            )

        monkeypatch.setattr("dev.dull.wysentry.runner.subprocess.run", run)
        return calls

    return install


def _clean():
    return {
        "total_packages": 1,
        "vulnerabilities": [],
        "maintenance_issues": [],
        "partial": False,
        "failed_sources": [],
        "warnings": [],
        "failing": None,
    }


def test_passing_audit_and_config(tmp_path, audit_response, capsys):
    project = tmp_path / "project"
    project.mkdir()
    config = tmp_path / "pysentry.toml"
    config.write_text("[defaults]\nfail_on = 'high'\n")
    output = tmp_path / "TEST-wysentry.xml"
    calls = audit_response(_clean())
    assert main(["-c", str(config), "-o", str(output), str(project)]) == 0
    assert "--config" in calls[0] and str(config) in calls[0]
    assert "collected 1 projects" in capsys.readouterr().out
    assert ET.parse(output).getroot().attrib["failures"] == "0"


def test_vulnerable_project_includes_original_audit(tmp_path, audit_response):
    fixture = Path(__file__).resolve().parents[1] / "failures" / "vulnerable.json"
    audit_response(json.loads(fixture.read_text()), status=1)
    output = tmp_path / "TEST-wysentry.xml"
    assert main(["-o", str(output), str(tmp_path)]) == 1
    failure = ET.parse(output).getroot().find(".//testcase/failure")
    assert failure.get("type") == "PySentryViolation"
    assert (
        json.loads(failure.text)[0]["audit"]["vulnerabilities"][0]["id"] == "TEST-0001"
    )


def test_below_threshold_findings_remain_passing(tmp_path, audit_response, capsys):
    report = _clean()
    report["vulnerabilities"] = [{"id": "TEST-0002", "severity": "low"}]
    audit_response(report)
    output = tmp_path / "TEST-wysentry.xml"
    assert main(["-o", str(output), str(tmp_path)]) == 0
    captured = capsys.readouterr()
    assert "below the configured failure threshold" in captured.out
    assert "TEST-0002" in captured.out
    assert ET.parse(output).getroot().attrib["failures"] == "0"
    warning_output = ET.parse(output).getroot().find(".//testcase/system-out").text
    assert "below the configured failure threshold" in warning_output
    assert "TEST-0002" in warning_output


@pytest.mark.parametrize("status", [0, 2])
def test_partial_audit_never_passes(tmp_path, audit_response, capsys, status):
    report = _clean()
    report["partial"] = True
    report["failed_sources"] = ["example-source"]
    audit_response(report, status=status)
    output = tmp_path / "TEST-wysentry.xml"
    assert main(["-o", str(output), str(tmp_path)]) == 2
    assert "incomplete" in capsys.readouterr().err
    root = ET.parse(output).getroot()
    assert root.find(".//testcase/error") is not None
    assert root.find(".//testcase/skipped") is not None


def test_missing_report_is_tool_error(tmp_path, audit_response):
    audit_response(None)
    output = tmp_path / "TEST-wysentry.xml"
    assert main(["-o", str(output), str(tmp_path)]) == 2
    assert ET.parse(output).getroot().find(".//testcase/error") is not None


def test_version_combines_wrapper_and_pysentry(capsys):
    assert main(["--version"]) == 0
    assert " + pysentry-rs " in capsys.readouterr().out


def test_native_warnings_are_retained_in_cli_and_junit(
    tmp_path, audit_response, capsys
):
    report = _clean()
    report["warnings"] = ["Optional advisory source unavailable"]
    audit_response(report)
    output = tmp_path / "TEST-wysentry.xml"
    assert main(["-o", str(output), str(tmp_path)]) == 0
    captured = capsys.readouterr()
    assert "warnings summary" in captured.out
    assert "Optional advisory source unavailable" in captured.out
    root = ET.parse(output).getroot()
    assert root.get("failures") == root.get("errors") == "0"
    assert "Optional advisory source unavailable" in root.find(".//system-out").text
