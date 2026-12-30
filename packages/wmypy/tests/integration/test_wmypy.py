"""Exercise the installed mypy backend and the public wrapper contract."""

import json
import xml.etree.ElementTree as ET
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path

import pytest
from devdull.orchestrator.cli import main as dull
from devdull.wmypy import __version__
from devdull.wmypy.cli import main

pytestmark = pytest.mark.integration


def test_version_uses_common_json_format(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test version uses common json format."""
    monkeypatch.chdir(tmp_path)
    assert main(["--version"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "name": "wmypy",
        "version": __version__,
        "backends": {"mypy": version("mypy")},
    }
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("status", [0, 1, 2])
def test_audit_lists_clean_findings_and_incomplete_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    status: int,
) -> None:
    """Test audit lists clean findings and incomplete files."""
    monkeypatch.chdir(tmp_path)
    Path("clean.py").write_text("VALUE: int = 1\n", encoding="utf-8")
    source = ("VALUE: str = 'ok'\n", "VALUE: str = 1\n", "VALUE = (\n")[status]
    Path("checked.py").write_text(source, encoding="utf-8")
    assert main([".", "checked.py"]) == status
    assert Path("checked.py").read_text(encoding="utf-8") == source
    assert not Path(".mypy_cache").exists()
    output = capsys.readouterr().out
    assert output.startswith(" Wmypy session starts ".center(80, "="))
    assert "mypy [type check]" in output
    assert "collected 2 files" in output
    assert f"clean.py {'SKIPPED' if status == 2 else 'PASSED'}" in output
    assert f"checked.py {'PASSED' if status == 0 else 'FAILED'}" in output
    if status == 1:
        assert "assignment: Incompatible types" in output
    if status == 2:
        assert " ERRORS " in output
    junit = ET.parse("TEST-wmypy.xml").getroot()
    cases = {
        case.get("file"): case
        for case in junit.findall(".//testcase")
        if case.get("file")
    }
    assert set(cases) == {"checked.py", "clean.py"}
    assert (cases["checked.py"].find("failure") is not None) == (status != 0)
    assert (cases["clean.py"].find("skipped") is not None) == (status == 2)
    assert len(junit.findall(".//error")) == int(status == 2)


def test_controller_uses_mypy_config_and_common_platform_folders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test controller uses mypy config and common platform folders."""
    monkeypatch.chdir(tmp_path)
    Path("pyproject.toml").write_text(
        '[tool.mypy]\nfiles = ["src"]\nexclude = "excluded/"\n'
        '[tool.devdull.discovery]\ninclude-folders = [".project"]\n',
        encoding="utf-8",
    )
    expected = {
        "src/main.py",
        "src/.azure-pipelines/build.py",
        "src/.azuredevops/release.py",
        "src/.project/setup.py",
    }
    for filename in expected | {
        "outside.py",
        "src/.github/actions.py",
        "src/.hidden.py",
        "src/excluded/skip.py",
        "src/.project/excluded/helper.py",
    }:
        path = Path(filename)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("VALUE: int = 1\n", encoding="utf-8")
    assert dull(["--check", "--platform", "azure-devops", "wmypy"]) == 0
    assert "wmypy PASSED (exit 0" in capsys.readouterr().out
    cases = ET.parse("TEST-wmypy.xml").findall(".//testcase")
    assert {case.get("file") for case in cases} == expected


def test_required_tools_are_available(
    check_tool_requirements: Callable[[str], None],
) -> None:
    """Test required tools are available."""
    check_tool_requirements("wmypy")
