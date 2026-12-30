"""Verify native tomllint diagnostics and the controller's reporting contract."""

import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path

import pytest
from devdull.wtomllint.cli import main
from pytest_subprocess import FakeProcess

pytestmark = pytest.mark.integration


def test_required_tools_are_available(
    check_tool_requirements: Callable[[str], None],
) -> None:
    """Verify that the required tools for wtomllint are available."""
    check_tool_requirements("wtomllint")


def test_version_uses_backend_metadata(capsys: pytest.CaptureFixture[str]) -> None:
    """Verify that the version reported by wtomllint matches the backend metadata."""
    assert main(["--version"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["name"] == "wtomllint"
    assert report["backends"] == {"tomllint": version("tomllint")}


@pytest.mark.parametrize("broken", ["value =\n", "value = [", b"value = '\xff'"])
def test_audit_lists_all_selected_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    broken: str | bytes,
) -> None:
    """Verify that the audit lists all selected files and reports their status."""
    monkeypatch.chdir(tmp_path)
    clean = b"[settings]\nenabled = true\n"
    (tmp_path / "good config.toml").write_bytes(clean)
    payload = broken if isinstance(broken, bytes) else broken.encode()
    (tmp_path / "broken.toml").write_bytes(payload)
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "config.toml").write_bytes(clean)
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "not-scanned.toml").write_bytes(payload)

    assert main([]) == 1
    output = capsys.readouterr().out
    assert "good config.toml PASSED" in output
    assert "broken.toml FAILED" in output
    assert "not-scanned.toml" not in output
    cases = ET.parse("TEST-wtomllint.xml").findall(".//testcase")
    assert {case.get("file") for case in cases} == {
        "good config.toml",
        "broken.toml",
        ".github/config.toml",
    }
    assert len([case for case in cases if case.find("failure") is not None]) == 1
    assert (tmp_path / "good config.toml").read_bytes() == clean
    assert (tmp_path / "broken.toml").read_bytes() == payload


def test_controller_runs_tomllint_with_custom_report_directory(tmp_path: Path) -> None:
    """Verify that the controller runs tomllint with a custom report directory."""
    (tmp_path / "settings.toml").write_text("enabled = true\n", encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "devdull.orchestrator",
            "--check",
            "wtomllint",
            "--output-dir",
            "reports",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "wtomllint PASSED" in result.stdout
    root = ET.parse(tmp_path / "reports/TEST-wtomllint.xml").getroot()
    assert root.attrib == {"tests": "1", "failures": "0", "errors": "0", "skipped": "0"}


def test_unreadable_target_is_a_tooling_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fp: FakeProcess
) -> None:
    """Verify that an unreadable target is reported as a tooling error."""
    monkeypatch.chdir(tmp_path)
    Path("input.toml").write_text("enabled = true\n", encoding="utf-8")
    fp.register(
        [sys.executable, "-m", "devdull.wtomllint.backend", fp.any()],
        stdout=json.dumps(
            [{"filename": str(tmp_path / "input.toml"), "error": "Permission denied"}]
        ),
    )
    assert main([]) == 2
    root = ET.parse("TEST-wtomllint.xml").getroot()
    assert root.attrib == {"tests": "2", "failures": "0", "errors": "1", "skipped": "1"}
    error = root.find(".//error")
    assert error is not None
    assert "Permission denied" in error.attrib["message"]
