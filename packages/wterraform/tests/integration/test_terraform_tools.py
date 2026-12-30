"""Check real Terraform/TFLint results, per-file reports and non-modification."""

# Wrapper integration suites intentionally share subprocess fixture structure.
# pylint: disable=duplicate-code

import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


@pytest.fixture(name="samples")
def fixture_samples(tmp_path: Path) -> Path:
    """Provide a temporary copy of the sample Terraform configurations."""
    source = Path(__file__).resolve().parents[1] / "failures"
    destination = tmp_path / "samples"
    shutil.copytree(source, destination)
    return destination


def run_wterraform(
    directory: Path, *arguments: str
) -> subprocess.CompletedProcess[str]:
    """Run the wterraform tool with the given arguments in the specified directory."""
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "devdull.wterraform",
            *arguments,
        ],
        cwd=directory,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "CHECKPOINT_DISABLE": "1"},
    )


@pytest.mark.parametrize(
    "sample,expected,files",
    [
        ("passing", 0, 2),
        ("formatting", 1, 2),
        ("lint", 1, 1),
        ("syntax", 1, 1),
    ],
)
def test_real_sample_outcomes_and_unchanged_bytes(
    tmp_path: Path, samples: Path, sample: str, expected: int, files: int
) -> None:
    """Test that running wterraform on a sample produces the expected outcome and
    does not modify files."""
    directory = samples / sample
    original = {path: path.read_bytes() for path in directory.iterdir()}
    completed = run_wterraform(tmp_path, str(directory))
    assert completed.returncode == expected, completed.stdout + completed.stderr
    report = ET.parse(tmp_path / "TEST-wterraform.xml").getroot()
    assert report.get("tests") == str(files)
    assert report.get("errors") == "0"
    assert "Wterraform session starts" in completed.stdout
    assert "collected " in completed.stdout
    assert "terraform + tflint unavailable" not in completed.stdout
    assert "Terraform v" in completed.stdout
    assert all(path.read_bytes() == content for path, content in original.items())
    cases = report.findall(".//testcase")
    assert all(len(case.findall("failure")) <= 1 for case in cases)
    if expected:
        assert "FAILURES" in completed.stdout
        assert any(case.find("failure") is not None for case in cases)
    else:
        assert all(case.find("failure") is None for case in cases)


def test_recursive_inventory_and_multiple_diagnostics_per_failed_file(
    tmp_path: Path, samples: Path
) -> None:
    """Test that wterraform correctly inventories files recursively and reports multiple
    diagnostics per failed file."""
    original = {
        path: path.read_bytes() for path in samples.rglob("*") if path.is_file()
    }
    completed = run_wterraform(tmp_path, str(samples))
    assert completed.returncode == 1, completed.stdout + completed.stderr
    root = ET.parse(tmp_path / "TEST-wterraform.xml").getroot()
    assert root.get("tests") == "6"
    assert root.get("errors") == "0"
    syntax = root.find(".//testcase[@name='samples/syntax/main.tf']/failure")
    assert syntax is not None
    assert syntax.text is not None
    diagnostics = json.loads(syntax.text)
    assert {item["tool"] for item in diagnostics} == {"terraform fmt", "tflint"}
    assert all(path.read_bytes() == content for path, content in original.items())


def test_single_file_keeps_siblings_in_audit_and_honours_config(
    tmp_path: Path, samples: Path
) -> None:
    """Test that running wterraform on a single file keeps sibling files in the audit
    and respects the custom configuration."""
    config = tmp_path / "custom.tflint.hcl"
    config.write_text("config {\n  disabled_by_default = true\n}\n", encoding="utf-8")
    module = samples / "lint"
    (module / "extra.tf").write_text(
        'output "extra" {\n  value = "hello"\n}\n', encoding="utf-8"
    )
    completed = run_wterraform(tmp_path, str(module / "main.tf"), "-c", str(config))
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert ET.parse(tmp_path / "TEST-wterraform.xml").getroot().get("tests") == "2"


def test_nonstandard_varfile_spelling_and_json_context_are_checked(
    tmp_path: Path, samples: Path
) -> None:
    """Test that nonstandard varfile spellings and JSON context files are correctly
    checked by wterraform."""
    module = samples / "passing"
    alias = module / "test.tfvar"
    alias.write_text('message="hello"\n', encoding="utf-8")
    (module / "test.tfvars.json").write_text('{"message": "hello"}\n', encoding="utf-8")
    completed = run_wterraform(tmp_path, str(alias))
    assert completed.returncode == 1, completed.stdout + completed.stderr
    root = ET.parse(tmp_path / "TEST-wterraform.xml").getroot()
    assert root.get("tests") == "4"
    assert root.get("errors") == "0"
    failure = root.find(".//testcase[@name='samples/passing/test.tfvar']/failure")
    assert failure is not None
    assert failure.text is not None
    assert json.loads(failure.text)[0]["code"] == "terraform-fmt"
    assert alias.read_text() == 'message="hello"\n'


def test_invalid_tflint_config_is_an_error_not_a_passing_scan(
    tmp_path: Path, samples: Path
) -> None:
    """Test that an invalid TFLint configuration results in an error and not a passing
    scan."""
    config = tmp_path / "invalid.hcl"
    config.write_text("config {\n", encoding="utf-8")
    completed = run_wterraform(tmp_path, str(samples / "passing"), "-c", str(config))
    assert completed.returncode == 2, completed.stdout + completed.stderr
    root = ET.parse(tmp_path / "TEST-wterraform.xml").getroot()
    assert root.get("errors") == "1"
    assert root.get("skipped") == "2"
    assert "PASSED" not in completed.stdout


def test_orchestrator_discovers_and_runs_terraform_wrapper(  # pylint: disable=unused-argument
    tmp_path: Path, samples: Path
) -> None:
    """Test that the orchestrator can discover and run the wterraform wrapper."""
    completed = subprocess.run(
        [sys.executable, "-m", "devdull.orchestrator", "--check", "wterraform"],
        cwd=samples / "passing",
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "CHECKPOINT_DISABLE": "1"},
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "wterraform PASSED" in completed.stdout
    assert (samples / "passing" / "TEST-wterraform.xml").is_file()


def test_required_tools_are_available(
    check_tool_requirements: Callable[[str], None],
) -> None:
    """Test that the required tools for wterraform are available."""
    check_tool_requirements("wterraform")
