import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from dev.dull.wandit.cli import main


pytestmark = pytest.mark.integration


@pytest.fixture
def samples(tmp_path):
    source = Path(__file__).resolve().parents[1] / "failures"
    destination = tmp_path / "samples"
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns("README.md"))
    return destination


def test_reports_pass_and_failure(tmp_path, samples, capsys):
    report = tmp_path / "TEST-wandit.xml"
    assert main(["-o", str(report), str(samples)]) == 1
    output = capsys.readouterr().out
    assert "Wandit session starts" in output
    assert f"{samples / 'valid.py'} PASSED" in output
    assert f"{samples / 'assertion.py'} FAILED" in output
    assert "short test summary info" in output
    assert "1 failed, 1 passed" in output
    root = ET.parse(report).getroot()
    assert root.attrib == {"tests": "2", "failures": "1", "errors": "0", "skipped": "0"}
    cases = {Path(case.get("file")).name: case for case in root.findall(".//testcase")}
    assert cases["valid.py"].find("failure") is None
    assert cases["assertion.py"].find("failure").get("type") == "BanditViolation"
    assert "B101" in cases["assertion.py"].find("failure").get("message")


@pytest.mark.parametrize(
    "filename,content",
    [
        ("config.yaml", "skips: [B101]\n"),
        ("config.toml", '[tool.bandit]\nskips = ["B101"]\n'),
        ("config.ini", "[bandit]\nskips = B101\n"),
    ],
)
def test_configuration_changes_findings(tmp_path, samples, filename, content):
    config = tmp_path / filename
    config.write_text(content)
    report = tmp_path / "TEST-wandit.xml"
    assert main(["-c", str(config), "-o", str(report), str(samples)]) == 0
    assert ET.parse(report).getroot().attrib["failures"] == "0"


def test_invalid_python_reports_error_not_pass(tmp_path, capsys):
    source = tmp_path / "bad.py"
    source.write_text("def broken(:\n")
    report = tmp_path / "TEST-wandit.xml"
    assert main(["-o", str(report), str(source)]) == 2
    captured = capsys.readouterr()
    assert " ERRORS " in captured.out
    assert "could not scan" in captured.err
    root = ET.parse(report).getroot()
    assert root.find(".//testcase/error") is not None
    assert root.find(".//testcase/skipped") is not None


def test_virtual_environments_are_excluded_but_can_be_explicitly_included(tmp_path):
    source = tmp_path / "source.py"
    source.write_text("value = 1\n")
    for dirname in (".venv", ".venv-extra", "venv", ".env", "env"):
        environment = tmp_path / "nested" / dirname
        environment.mkdir(parents=True)
        (environment / "issue.py").write_text("assert True\n")
    report = tmp_path / "TEST-wandit.xml"

    assert main(["-o", str(report), str(tmp_path)]) == 0
    cases = ET.parse(report).getroot().findall(".//testcase")
    assert {case.get("file") for case in cases} == {str(source)}

    assert main(["--include-virtualenvs", "-o", str(report), str(tmp_path)]) == 1
    assert ET.parse(report).getroot().attrib["failures"] == "5"


@pytest.mark.parametrize("automatic", [False, True])
def test_ini_exclusions_are_preserved(tmp_path, automatic):
    config = tmp_path / ".bandit"
    config.write_text("[bandit]\nexclude = excluded\n")
    excluded = tmp_path / "excluded"
    excluded.mkdir()
    (excluded / "issue.py").write_text("assert True\n")
    source = tmp_path / "source.py"
    source.write_text("value = 1\n")
    report = tmp_path / "TEST-wandit.xml"
    options = [] if automatic else ["--config", str(config)]

    assert main([*options, "-o", str(report), str(tmp_path)]) == 0
    cases = ET.parse(report).getroot().findall(".//testcase")
    assert {case.get("file") for case in cases} == {str(source)}


def test_version_combines_wrapper_and_bandit(capsys):
    assert main(["--version"]) == 0
    assert " + bandit " in capsys.readouterr().out
