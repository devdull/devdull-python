import json
import xml.etree.ElementTree as ET
from pathlib import Path
import shutil

import pytest

from dev.dull.wpymarkdown.cli import main


pytestmark = pytest.mark.integration


@pytest.fixture
def failure_samples(tmp_path):
    source = Path(__file__).resolve().parents[1] / "failures"
    destination = tmp_path / "samples"
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns("README.md"))
    return destination


def test_reports_markdown_passes_and_failures_as_junit(tmp_path, failure_samples, capsys):
    report = tmp_path / "TEST-wpymarkdown.xml"
    environment = failure_samples / ".venv-test"
    environment.mkdir()
    (environment / "dependency.md").write_text("A generated dependency document.\n")

    assert main(["-o", str(report), str(failure_samples)]) == 1

    output = capsys.readouterr().out
    assert "Wpymarkdown session starts" in output
    assert "pymarkdownlnt [show files]" in output
    assert "pymarkdownlnt [lint]" in output
    assert "collected 2 files" in output
    assert f"{failure_samples / 'valid.md'} PASSED" in output
    assert f"{failure_samples / 'missing_blank_lines.md'} FAILED" in output
    assert output.index("FAILURES") < output.index("short test summary info")
    assert "MD022:" in output
    assert f"generated JUnit XML file: {report}" in output
    assert "1 failed, 1 passed" in output
    assert "2 files," in output and "diagnostics" in output

    root = ET.parse(report).getroot()
    assert root.attrib == {"tests": "2", "failures": "1", "errors": "0", "skipped": "0"}
    cases = {Path(case.get("file")).name: case for case in root.findall(".//testcase")}
    assert cases["valid.md"].find("failure") is None
    failure = cases["missing_blank_lines.md"].find("failure")
    assert failure.get("type") == "PyMarkdownViolation"
    diagnostics = json.loads(failure.text)
    assert diagnostics[0]["code"] == "MD022"


def test_config_file_is_passed_to_pymarkdown(tmp_path, failure_samples, capsys):
    config = tmp_path / "pymarkdown.yaml"
    config.write_text("plugins:\n  md022:\n    enabled: false\n")
    report = tmp_path / "TEST-wpymarkdown.xml"

    assert main(
        [
            "--config",
            str(config),
            "-o",
            str(report),
            str(failure_samples / "missing_blank_lines.md"),
        ]
    ) == 0

    output = capsys.readouterr().out
    assert f"configfile: {config}" in output
    assert "1 passed" in output
    assert "FAILURES" not in output
    root = ET.parse(report).getroot()
    assert root.attrib == {"tests": "1", "failures": "0", "errors": "0", "skipped": "0"}


def test_tool_error_is_visible_in_terminal_and_report(tmp_path, failure_samples, capsys):
    report = tmp_path / "TEST-wpymarkdown.xml"
    assert main(
        ["--config", str(tmp_path / "missing.yaml"), "-o", str(report), str(failure_samples)]
    ) == 2

    captured = capsys.readouterr()
    assert " ERRORS " in captured.out
    assert "1 error" in captured.out
    assert "wpymarkdown:" in captured.err
    assert ET.parse(report).getroot().find(".//testcase/error") is not None


def test_version_combines_wrapper_and_pymarkdown(capsys):
    assert main(["--version"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["name"] == "wpymarkdown"
    assert output["version"]
    assert output["backends"]["pymarkdownlnt"]


def test_required_tools_are_available(check_tool_requirements):
    check_tool_requirements("wpymarkdown")
