import json
import subprocess
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from dev.dull.wpysentry.cli import main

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

        monkeypatch.setattr("dev.dull.pytest.pytest.subprocess.run", run)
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
    output = tmp_path / "TEST-wpysentry.xml"
    calls = audit_response(_clean())
    assert main(["-c", str(config), "-o", str(output), str(project)]) == 0
    assert "--config" in calls[0] and str(config) in calls[0]
    terminal = capsys.readouterr().out
    assert f"discovered testpaths: {project.resolve()}" in terminal
    assert "pysentry-rs [json]" in terminal
    assert "collected 1 projects" in terminal
    assert ET.parse(output).getroot().attrib["failures"] == "0"


def test_vulnerable_project_includes_original_audit(tmp_path, audit_response):
    fixture = Path(__file__).resolve().parents[1] / "failures" / "vulnerable.json"
    audit_response(json.loads(fixture.read_text()), status=1)
    output = tmp_path / "TEST-wpysentry.xml"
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
    output = tmp_path / "TEST-wpysentry.xml"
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
    output = tmp_path / "TEST-wpysentry.xml"
    assert main(["-o", str(output), str(tmp_path)]) == 2
    assert "incomplete" in capsys.readouterr().err
    root = ET.parse(output).getroot()
    assert root.find(".//testcase/error") is not None
    assert root.find(".//testcase/skipped") is not None


def test_missing_report_is_tool_error(tmp_path, audit_response):
    audit_response(None)
    output = tmp_path / "TEST-wpysentry.xml"
    assert main(["-o", str(output), str(tmp_path)]) == 2
    assert ET.parse(output).getroot().find(".//testcase/error") is not None


def test_version_combines_wrapper_and_path_pysentry(capsys, fp):
    fp.register(["pysentry-rs", "--version"], stdout="pysentry 0.5.9\n")
    assert main(["--version"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["name"] == "wpysentry"
    assert output["version"]
    assert output["backends"]["pysentry-rs"] == "0.5.9"


def test_native_warnings_are_retained_in_cli_and_junit(
    tmp_path, audit_response, capsys
):
    report = _clean()
    report["warnings"] = ["Optional advisory source unavailable"]
    audit_response(report)
    output = tmp_path / "TEST-wpysentry.xml"
    assert main(["-o", str(output), str(tmp_path)]) == 0
    captured = capsys.readouterr()
    assert "warnings summary" in captured.out
    assert "Optional advisory source unavailable" in captured.out
    root = ET.parse(output).getroot()
    assert root.get("failures") == root.get("errors") == "0"
    assert "Optional advisory source unavailable" in root.find(".//system-out").text


def test_subprojects_get_independent_junit_results(tmp_path, monkeypatch, capsys):
    for name in ("good", "findings", "incomplete", ".venv/ignored", "build/ignored"):
        folder = tmp_path / name
        folder.mkdir(parents=True)
        (folder / "pyproject.toml").write_text("[project]\nname = 'fixture'\n")

    def run(arguments, **kwargs):
        project = kwargs["cwd"].name
        assert Path(arguments[-1]) == kwargs["cwd"]
        report = _clean()
        status = 0
        if project == "findings":
            report["vulnerabilities"] = [{"id": "TEST-0001", "severity": "high"}]
            status = 1
        if project == "incomplete":
            report["partial"] = True
        output = Path(arguments[arguments.index("--output") + 1])
        output.write_text(json.dumps(report))
        return subprocess.CompletedProcess(arguments, status, stdout="", stderr="")

    monkeypatch.setattr("dev.dull.pytest.pytest.subprocess.run", run)
    output = tmp_path / "TEST-wpysentry.xml"
    assert main([str(tmp_path), "-o", str(output)]) == 2
    messages = capsys.readouterr()
    assert "collected 3 projects" in messages.out
    assert "good PASSED" in messages.out
    assert "findings FAILED" in messages.out
    assert "incomplete SKIPPED" in messages.out
    root = ET.parse(output).getroot()
    assert root.attrib == {"tests": "4", "failures": "1", "errors": "1", "skipped": "1"}


def test_workspace_members_use_separate_lock_scopes(tmp_path, monkeypatch):
    (tmp_path / "pyproject.toml").write_text(
        '[tool.uv.workspace]\nmembers = ["apps/*"]\n'
    )
    for name in ("api", "worker"):
        folder = tmp_path / "apps" / name
        folder.mkdir(parents=True)
        (folder / "pyproject.toml").write_text(f"[project]\nname = '{name}'\n")
    (tmp_path / "uv.lock").write_text(
        "version = 1\n"
        '[manifest]\nmembers = ["api", "worker"]\n'
        '[manifest.dependency-groups]\ndev = [{name = "pytest"}]\n'
        '[[package]]\nname = "api"\nversion = "1"\nsource = {editable = "apps/api"}\n'
        'dependencies = [{name = "requests"}]\n'
        '[[package]]\nname = "worker"\nversion = "1"\nsource = {editable = "apps/worker"}\n'
        'dependencies = [{name = "click"}]\n'
        '[[package]]\nname = "pytest"\nversion = "1"\n'
        '[[package]]\nname = "requests"\nversion = "1"\n'
        'dependencies = [{name = "urllib3"}]\n'
        '[[package]]\nname = "urllib3"\nversion = "1"\n'
        '[[package]]\nname = "click"\nversion = "1"\n'
    )
    observed = {}

    def run(arguments, **kwargs):
        staged = Path(arguments[-1])
        lock = tomllib.loads((staged / "uv.lock").read_text())
        observed[kwargs["cwd"]] = {package["name"] for package in lock["package"]}
        output = Path(arguments[arguments.index("--output") + 1])
        output.write_text(json.dumps(_clean()))
        return subprocess.CompletedProcess(arguments, 0, stdout="", stderr="")

    monkeypatch.setattr("dev.dull.pytest.pytest.subprocess.run", run)
    output = tmp_path / "TEST-wpysentry.xml"
    assert main([str(tmp_path), "-o", str(output)]) == 0
    assert observed == {
        tmp_path: {"pytest"},
        tmp_path / "apps/api": {"api", "requests", "urllib3"},
        tmp_path / "apps/worker": {"worker", "click"},
    }
    assert ET.parse(output).getroot().attrib["tests"] == "3"
