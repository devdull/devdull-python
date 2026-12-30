"""Exercise Wjson's public CLI and default orchestrator registration."""

# Wrapper integration suites intentionally share subprocess fixture structure.
# pylint: disable=duplicate-code

import json
import os
import platform
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import pytest
from devdull.wjson import __version__

pytestmark = pytest.mark.integration


@pytest.fixture(name="samples")
def fixture_samples(tmp_path: Path) -> Path:
    """Provide the samples fixture."""
    source = Path(__file__).resolve().parents[1] / "failures"
    destination = tmp_path / "samples"
    shutil.copytree(source, destination)
    return destination


def run_wjson(directory: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Implement the run wjson helper."""
    return subprocess.run(
        [sys.executable, "-m", "devdull.wjson", *arguments],
        cwd=directory,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


@pytest.mark.parametrize(
    "policy,failed,warnings", [("warn", 2, 2), ("error", 3, 0), ("allow", 2, 2)]
)
def test_all_files_are_reported_and_duplicate_policy_is_respected(
    tmp_path: Path, samples: Path, policy: str, failed: int, warnings: int
) -> None:
    """Test all files are reported and duplicate policy is respected."""
    original = {path: path.read_bytes() for path in samples.glob("*.json")}
    completed = run_wjson(tmp_path, str(samples), "--duplicate-keys", policy)
    assert completed.returncode == 1, completed.stdout + completed.stderr
    root = ET.parse(tmp_path / "TEST-wjson.xml").getroot()
    assert root.attrib == {
        "tests": "4",
        "failures": str(failed),
        "errors": "0",
        "skipped": "0",
    }
    cases = {case.get("name"): case for case in root.findall(".//testcase")}
    assert set(cases) == {f"samples/{path.name}" for path in original}
    assert all(len(case.findall("failure")) <= 1 for case in cases.values())
    duplicate = cases["samples/duplicate_keys.json"]
    if warnings:
        warning_output = duplicate.findtext("system-out", "")
        assert '"enabled" repeated; first defined at 2:3' in warning_output
        assert '"name" repeated; first defined at 5:5' in warning_output
        assert "warnings summary" in completed.stdout
        assert "2 warnings" in completed.stdout
        assert duplicate.find("failure") is None
        if policy == "allow":
            assert "enforcement skipped" in warning_output
            assert '"check_status": "skipped"' in warning_output
    else:
        diagnostics = json.loads(duplicate.findtext("failure", ""))
        assert [item["key"] for item in diagnostics] == ["enabled", "name"]
    constants = json.loads(
        cases["samples/non_json_constants.json"].findtext("failure", "")
    )
    assert [item["code"] for item in constants] == ["json-constant"] * 3
    assert "Wjson session starts" in completed.stdout
    assert "stdlib json (Python" in completed.stdout
    assert "discovered testpaths:" in completed.stdout
    assert "json [discovery]" in completed.stdout
    assert "json [validation]" in completed.stdout
    assert "collected 4 files" in completed.stdout
    assert "FAILURES" in completed.stdout
    assert all(path.read_bytes() == data for path, data in original.items())


def test_default_context_warns_and_custom_report_retains_file_audit(
    tmp_path: Path,
) -> None:
    """Test default context warns and custom report retains file audit."""
    directory = tmp_path / "café_雪"
    directory.mkdir()
    source = directory / "settings.JSON"
    source.write_text('{"café": 1, "café": 2}', encoding="utf-8")
    completed = run_wjson(directory, "-o", "reports/TEST-custom.xml")
    assert completed.returncode == 0, completed.stderr
    assert "PASSED" in completed.stdout
    assert "WARNING duplicate-key" in completed.stdout
    assert "first defined at 1:2" in completed.stdout
    assert "1 warning" in completed.stdout
    assert "FAILURES" not in completed.stdout
    case = ET.parse(directory / "reports/TEST-custom.xml").getroot().find(".//testcase")
    assert case is not None
    assert case.get("name") == "settings.JSON"
    assert case.find("failure") is None
    assert "Warnings:" in case.findtext("system-out", "")


def test_fail_on_duplicates_and_allow_modes_are_available_on_cli(
    tmp_path: Path,
) -> None:
    """Test fail on duplicates and allow modes are available on cli."""
    (tmp_path / "duplicate.json").write_text('{"a": 1, "a": 2}')
    failed = run_wjson(tmp_path, "--fail-on-duplicate-keys")
    assert failed.returncode == 1, failed.stderr
    assert "FAILED" in failed.stdout
    allowed = run_wjson(tmp_path, "--duplicate-keys", "allow")
    assert allowed.returncode == 0, allowed.stderr
    assert "WARNING" in allowed.stdout
    assert "enforcement skipped" in allowed.stdout
    case = ET.parse(tmp_path / "TEST-wjson.xml").getroot().find(".//testcase")
    assert case is not None
    assert case.find("failure") is None
    assert case.find("skipped") is None
    assert "enforcement skipped" in case.findtext("system-out", "")


def test_version_is_informational_and_does_not_scan_or_create_report(
    tmp_path: Path,
) -> None:
    """Test version is informational and does not scan or create report."""
    (tmp_path / "broken.json").write_text("{")
    completed = run_wjson(tmp_path, "--version")
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == {
        "name": "wjson",
        "version": __version__,
        "backends": {"python": platform.python_version()},
    }
    assert not (tmp_path / "TEST-wjson.xml").exists()


def test_orchestrator_runs_wjson_with_warning_defaults(tmp_path: Path) -> None:
    """Test orchestrator runs wjson with warning defaults."""
    (tmp_path / "duplicate.json").write_text('{"key": 1, "key": 2}')
    completed = subprocess.run(
        [sys.executable, "-m", "devdull.orchestrator", "--check", "wjson"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "wjson PASSED" in completed.stdout
    assert "WARNING duplicate-key" in completed.stdout
    root = ET.parse(tmp_path / "TEST-wjson.xml").getroot()
    assert root.get("tests") == "1"
    assert root.get("failures") == "0"


def test_required_tools_are_available(
    check_tool_requirements: Callable[[str], None],
) -> None:
    """Test required tools are available."""
    check_tool_requirements("wjson")
