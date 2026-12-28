"""Integration tests for wyamllint."""

# Wrapper integration suites intentionally exercise the same CLI contract.
# pylint: disable=duplicate-code

import json
import shutil
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import pytest
from devdull.wyamllint.cli import main

pytestmark = pytest.mark.integration


@pytest.fixture(name="failure_samples")
def fixture_failure_samples(tmp_path: Path) -> Path:
    """Fixture that copies failure samples to a temporary directory."""
    source = Path(__file__).resolve().parents[1] / "failures"
    destination = tmp_path / "samples"
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns("README.md"))
    return destination


def _config(path: Path, trailing_spaces: bool = True) -> Path:
    """Create a yamllint configuration file at the given path.

    Args:
        path: The directory where the configuration file will be created.
        trailing_spaces: Whether to enable or disable the trailing-spaces rule.

    Returns:
        The path to the created configuration file.
    """
    trailing = "enable" if trailing_spaces else "disable"
    config = path / "yamllint.yaml"
    config.write_text(
        "extends: default\n"
        "rules:\n"
        "  document-start: disable\n"
        "  truthy: disable\n"
        f"  trailing-spaces: {trailing}\n"
    )
    return config


def test_reports_passes_and_each_yaml_failure_as_junit(
    tmp_path: Path, failure_samples: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test that wyamllint reports passes and each YAML failure as JUnit."""
    report = tmp_path / "reports" / "TEST-wyamllint.xml"
    config = _config(tmp_path)

    assert main(["--config", str(config), "-o", str(report), str(failure_samples)]) == 1

    output = capsys.readouterr().out
    assert "Wyamllint session starts" in output
    assert f"configfile: {config}" in output
    assert "discovered testpaths:" in output
    assert "yamllint [show files]" in output
    assert "yamllint [lint]" in output
    assert "collected 4 files" in output
    assert f"{failure_samples / 'valid.yaml'} PASSED" in output
    assert f"{failure_samples / 'trailing_spaces.yaml'} FAILED" in output
    assert output.index("FAILURES") < output.index("short test summary info")
    assert "trailing-spaces:" in output
    assert f"generated JUnit XML file: {report}" in output
    assert "3 failed, 1 passed" in output
    assert "4 files, 3 diagnostics" in output

    root = ET.parse(report).getroot()
    assert root.attrib == {"tests": "4", "failures": "3", "errors": "0", "skipped": "0"}
    cases = {
        Path(case.attrib["file"]).name: case for case in root.findall(".//testcase")
    }
    assert set(cases) == {
        "valid.yaml",
        "duplicate_key.yaml",
        "invalid_syntax.yaml",
        "trailing_spaces.yaml",
    }
    assert cases["valid.yaml"].find("failure") is None
    failure = cases["duplicate_key.yaml"].find("failure")
    assert failure is not None
    assert failure.attrib["type"] == "YamlLintViolation"
    assert cases["invalid_syntax.yaml"].find("failure") is not None
    assert cases["trailing_spaces.yaml"].find("failure") is not None


def test_config_file_changes_the_lint_result(
    tmp_path: Path, failure_samples: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test that changing the configuration file affects the lint result."""
    report = tmp_path / "TEST-wyamllint.xml"
    config = _config(tmp_path, trailing_spaces=False)

    assert (
        main(
            [
                "--config",
                str(config),
                "-o",
                str(report),
                str(failure_samples / "trailing_spaces.yaml"),
            ]
        )
        == 0
    )

    output = capsys.readouterr().out
    assert "1 passed" in output
    assert "FAILURES" not in output
    root = ET.parse(report).getroot()
    assert root.attrib == {"tests": "1", "failures": "0", "errors": "0", "skipped": "0"}
    assert root.find(".//testcase/failure") is None


def test_tool_error_is_visible_in_terminal_and_report(
    tmp_path: Path, failure_samples: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test that tool errors are visible in both the terminal output and the report."""
    report = tmp_path / "TEST-wyamllint.xml"
    assert (
        main(
            [
                "--config",
                str(tmp_path / "missing.yaml"),
                "-o",
                str(report),
                str(failure_samples),
            ]
        )
        == 2
    )

    captured = capsys.readouterr()
    assert " ERRORS " in captured.out
    assert "1 error" in captured.out
    assert "wyamllint:" in captured.err
    assert ET.parse(report).getroot().find(".//testcase/error") is not None


def test_version_combines_wrapper_and_yamllint(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Test that the version output includes both the wrapper and yamllint."""
    assert main(["--version"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["name"] == "wyamllint"
    assert output["version"]
    assert output["backends"]["yamllint"]


def test_warnings_pass_and_recursive_scan_skips_generated_yaml(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test that warnings pass and that recursive scan skips generated YAML files."""
    generated = tmp_path / ".venv-test"
    generated.mkdir()
    (generated / "dependency.yaml").write_text("key: [\n", encoding="utf-8")
    (tmp_path / "warning.yaml").write_text("key: 1\n", encoding="utf-8")
    report = tmp_path / "TEST-wyamllint.xml"

    assert main(["-o", str(report), str(tmp_path)]) == 0
    captured = capsys.readouterr().out
    assert "warning.yaml PASSED [100%]" in captured
    assert "WARNING document-start" in captured
    assert "dependency.yaml" not in captured
    root = ET.parse(report).getroot()
    assert root.attrib == {"tests": "1", "failures": "0", "errors": "0", "skipped": "0"}
    assert "document-start" in root.findtext(".//system-out", "")


def test_required_tools_are_available(
    check_tool_requirements: Callable[[str], None],
) -> None:
    """Test that the required tools for wyamllint are available."""
    check_tool_requirements("wyamllint")
