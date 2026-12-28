"""Exercise the installed wrapper and verify Pylint's observed file inventory."""

import json
import subprocess
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


def _run(directory: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Implement the  run helper."""
    return subprocess.run(
        ["wpylint", *args], cwd=directory, capture_output=True, text=True, check=False
    )


def test_clean_and_mixed_scan_respect_configuration(tmp_path: Path) -> None:
    """Test clean and mixed scan respect configuration."""
    config = tmp_path / "pyproject.toml"
    config.write_text(
        '[tool.pylint.main]\nignore = ["ignored.py"]\n'
        "[tool.pylint.messages_control]\n"
        'disable = ["all"]\nenable = ["unused-import"]\n'
        '[tool.pylint.reports]\noutput-format = "text:extra.txt"\n',
        encoding="utf-8",
    )
    passing = tmp_path / "passing.py"
    passing.write_text("VALUE = 1\n", encoding="utf-8")
    failing = tmp_path / "failing.py"
    failing.write_text("import os\n", encoding="utf-8")
    ignored = tmp_path / "ignored.py"
    ignored.write_text("import os\n", encoding="utf-8")
    environment = tmp_path / ".venv-test"
    environment.mkdir()
    (environment / "excluded.py").write_text("import os\n", encoding="utf-8")
    generated = tmp_path / "build"
    generated.mkdir()
    (generated / "copy.py").write_text("import os\n", encoding="utf-8")
    before = {path: path.read_bytes() for path in tmp_path.rglob("*.py")}

    clean = _run(tmp_path, str(passing))
    assert clean.returncode == 0, clean.stdout + clean.stderr
    assert f"{passing.resolve()} PASSED [100%]" in clean.stdout

    mixed = _run(tmp_path, ".")
    assert mixed.returncode == 1, mixed.stdout + mixed.stderr
    assert "discovered testpaths:" in mixed.stdout and "pylint [json]" in mixed.stdout
    assert f"{failing.resolve()} FAILED [ 50%]" in mixed.stdout
    assert f"{passing.resolve()} PASSED [100%]" in mixed.stdout
    assert "help: Used when an imported module or variable is not used." in mixed.stdout
    assert "1 | import os" in mixed.stdout
    assert "Pylint findings by rule" in mixed.stdout
    assert "1  W0611 unused-import" in mixed.stdout
    report = ET.parse(tmp_path / "TEST-wpylint.xml").getroot()
    assert report.attrib == {
        "tests": "2",
        "failures": "1",
        "errors": "0",
        "skipped": "0",
    }
    assert [case.get("file") for case in report.findall(".//testcase")] == [
        "failing.py",
        "passing.py",
    ]
    failure = report.find(".//failure")
    assert failure is not None
    assert failure.text is not None
    assert json.loads(failure.text)[0]["pylint"]["messageId"] == "W0611"
    assert not (tmp_path / "extra.txt").exists()
    assert {path: path.read_bytes() for path in before} == before


def test_missing_pylint_config_publishes_tooling_error(tmp_path: Path) -> None:
    """Test missing pylint config publishes tooling error."""
    source = tmp_path / "source.py"
    source.write_text("VALUE = 1\n", encoding="utf-8")
    completed = _run(tmp_path, "--rcfile", "missing.toml", str(source))
    assert completed.returncode == 2, completed.stdout + completed.stderr
    assert "ERRORS" in completed.stdout
    report = ET.parse(tmp_path / "TEST-wpylint.xml").getroot()
    error = report.find(".//error")
    assert error is not None
    assert error.attrib["type"] == "PylintError"


def test_errors_only_reports_every_file_and_points_at_syntax_error(
    tmp_path: Path,
) -> None:
    """Test errors only reports every file and points at syntax error."""
    warning = tmp_path / "warning.py"
    warning.write_text('"""Warning fixture."""\n\nimport os\n', encoding="utf-8")
    broken = tmp_path / "broken.py"
    broken.write_text("VALUE = )\n", encoding="utf-8")

    completed = _run(tmp_path, "--errors-only", ".")
    assert completed.returncode == 1, completed.stdout + completed.stderr
    assert f"{broken.resolve()} FAILED [ 50%]" in completed.stdout
    assert f"{warning.resolve()} PASSED [100%]" in completed.stdout
    assert "W0611" not in completed.stdout
    assert "(1:9)" in completed.stdout
    assert "   1 | VALUE = )\n     |         ^" in completed.stdout
    report = ET.parse(tmp_path / "TEST-wpylint.xml").getroot()
    assert report.attrib == {
        "tests": "2",
        "failures": "1",
        "errors": "0",
        "skipped": "0",
    }
    failure = report.find(".//failure")
    assert failure is not None
    assert failure.text is not None
    assert json.loads(failure.text)[0]["location"] == {"row": 1, "column": 9}


def test_required_tools_are_available(
    check_tool_requirements: Callable[[str], None],
) -> None:
    """Test required tools are available."""
    check_tool_requirements("wpylint")
