"""Tests for wbandit."""

# Wrapper integration suites intentionally exercise the same CLI contract.
# pylint: disable=duplicate-code

import json
import shutil
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import pytest
from devdull.wbandit.cli import main

pytestmark = pytest.mark.integration


@pytest.fixture(name="samples")
def fixture_samples(tmp_path: Path) -> Path:
    """Provide the samples fixture."""
    source = Path(__file__).resolve().parents[1] / "failures"
    destination = tmp_path / "samples"
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns("README.md"))
    return destination


def test_reports_pass_and_failure(
    tmp_path: Path, samples: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test reports pass and failure."""
    report = tmp_path / "TEST-wbandit.xml"
    assert main(["-o", str(report), str(samples)]) == 1
    output = capsys.readouterr().out
    assert "Wbandit session starts" in output
    assert "discovered testpaths:" in output
    assert "bandit [json]" in output
    assert f"{samples / 'valid.py'} PASSED" in output
    assert f"{samples / 'assertion.py'} FAILED" in output
    assert "short test summary info" in output
    assert "assert value" in output
    assert "help: https://bandit.readthedocs.io/" in output
    assert "1 failed, 1 passed" in output
    root = ET.parse(report).getroot()
    assert root.attrib == {"tests": "2", "failures": "1", "errors": "0", "skipped": "0"}
    cases = {
        Path(case.attrib["file"]).name: case for case in root.findall(".//testcase")
    }
    assert cases["valid.py"].find("failure") is None
    failure = cases["assertion.py"].find("failure")
    assert failure is not None
    assert failure.attrib["type"] == "BanditViolation"
    assert "B101" in failure.attrib["message"]


@pytest.mark.parametrize(
    "filename,content",
    [
        ("config.yaml", "skips: [B101]\n"),
        ("config.toml", '[tool.bandit]\nskips = ["B101"]\n'),
        ("config.ini", "[bandit]\nskips = B101\n"),
    ],
)
def test_configuration_changes_findings(
    tmp_path: Path, samples: Path, filename: str, content: str
) -> None:
    """Test configuration changes findings."""
    config = tmp_path / filename
    config.write_text(content)
    report = tmp_path / "TEST-wbandit.xml"
    assert main(["-c", str(config), "-o", str(report), str(samples)]) == 0
    assert ET.parse(report).getroot().attrib["failures"] == "0"


def test_invalid_python_reports_error_not_pass(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test invalid python reports error not pass."""
    source = tmp_path / "bad.py"
    source.write_text("def broken(:\n")
    report = tmp_path / "TEST-wbandit.xml"
    assert main(["-o", str(report), str(source)]) == 2
    captured = capsys.readouterr()
    assert " ERRORS " in captured.out
    assert "could not scan" in captured.err
    root = ET.parse(report).getroot()
    assert root.find(".//testcase/error") is not None
    assert root.find(".//testcase/skipped") is not None


def test_virtual_environments_are_excluded_but_can_be_explicitly_included(
    tmp_path: Path
) -> None:
    """Test virtual environments are excluded but can be explicitly included."""
    source = tmp_path / "source.py"
    source.write_text("value = 1\n")
    for dirname in (".venv", ".venv-extra", "venv", ".env", "env"):
        environment = tmp_path / "nested" / dirname
        environment.mkdir(parents=True)
        (environment / "issue.py").write_text("assert True\n")
    report = tmp_path / "TEST-wbandit.xml"

    assert main(["-o", str(report), str(tmp_path)]) == 0
    cases = ET.parse(report).getroot().findall(".//testcase")
    assert {case.get("file") for case in cases} == {str(source)}

    assert main(["--include-virtualenvs", "-o", str(report), str(tmp_path)]) == 1
    assert ET.parse(report).getroot().attrib["failures"] == "5"


@pytest.mark.parametrize("automatic", [False, True])
def test_ini_exclusions_are_preserved(tmp_path: Path, automatic: bool) -> None:
    """Test ini exclusions are preserved."""
    config = tmp_path / ".bandit"
    config.write_text("[bandit]\nexclude = excluded\n")
    excluded = tmp_path / "excluded"
    excluded.mkdir()
    (excluded / "issue.py").write_text("assert True\n")
    source = tmp_path / "source.py"
    source.write_text("value = 1\n")
    report = tmp_path / "TEST-wbandit.xml"
    options = [] if automatic else ["--config", str(config)]

    assert main([*options, "-o", str(report), str(tmp_path)]) == 0
    cases = ET.parse(report).getroot().findall(".//testcase")
    assert {case.get("file") for case in cases} == {str(source)}


def test_recursive_scan_skips_build_copies(tmp_path: Path) -> None:
    """Test recursive scan skips build copies."""
    source = tmp_path / "source.py"
    source.write_text("VALUE = 1\n")
    generated = tmp_path / "nested" / "build"
    generated.mkdir(parents=True)
    (generated / "copy.py").write_text("assert True\n")
    report = tmp_path / "TEST-wbandit.xml"

    assert main(["-o", str(report), str(tmp_path)]) == 0
    assert [case.get("file") for case in ET.parse(report).findall(".//testcase")] == [
        str(source)
    ]


def test_pyproject_config_is_discovered_and_can_be_overridden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test pyproject config is discovered and can be overridden."""
    monkeypatch.chdir(tmp_path)
    project = tmp_path / "pyproject.toml"
    project.write_text(
        '[tool.bandit]\nexclude_dirs = ["invalid.py"]\n', encoding="utf-8"
    )
    (tmp_path / "invalid.py").write_text("def broken(:\n", encoding="utf-8")
    (tmp_path / "valid.py").write_text("VALUE = 1\n", encoding="utf-8")
    report = tmp_path / "report.xml"

    assert main(["-o", str(report)]) == 0
    assert f"configfile: {project.resolve()}" in capsys.readouterr().out
    cases = ET.parse(report).findall(".//testcase")
    assert [case.get("file") for case in cases] == ["valid.py"]

    override = tmp_path / "bandit.toml"
    override.write_text("[tool.bandit]\n", encoding="utf-8")
    assert main(["-c", str(override), "-o", str(report)]) == 2
    assert f"configfile: {override}" in capsys.readouterr().out
    assert ET.parse(report).find(".//error") is not None


def test_version_combines_wrapper_and_bandit(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Test version combines wrapper and bandit."""
    assert main(["--version"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["name"] == "wbandit"
    assert output["version"]
    assert output["backends"]["bandit"]


def test_required_tools_are_available(
    check_tool_requirements: Callable[[str], None],
) -> None:
    """Test required tools are available."""
    check_tool_requirements("wbandit")
