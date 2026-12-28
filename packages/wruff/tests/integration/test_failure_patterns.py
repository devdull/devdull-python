"""Verify Wruff against the checked-in samples using real Ruff diagnostics."""

import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

import pytest
from devdull.common.constants import TEXT_ENCODING

pytestmark = pytest.mark.integration


EXPECTED_CODES = {
    "passing.py": (),
    "long_line.py": (),
    "unused_import.py": ("F401",),
    "undefined_name.py": ("F821",),
    "unused_variable.py": ("F841",),
    "redefined_function.py": ("F811",),
    "undefined_export.py": ("F822",),
    "duplicate_dictionary_key.py": ("F601",),
    "empty_f_string.py": ("F541",),
    "bare_except.py": ("E722",),
    "late_import.py": ("E402",),
    "multiple_violations.py": ("F401", "F401", "F841", "F821"),
    "invalid_syntax.py": ("invalid-syntax", "invalid-syntax"),
}
SAMPLE_CASES = [
    pytest.param(
        filename,
        (),
        EXPECTED_CODES[filename],
        id=f"{len(EXPECTED_CODES[filename])}_diagnostics_{Path(filename).stem}",
    )
    # The directory test below checks every fixture and rule code together.
    # Individual invocations exercise the distinct per-file result shapes.
    for filename in (
        "passing.py",
        "unused_import.py",
        "multiple_violations.py",
        "invalid_syntax.py",
    )
] + [
    pytest.param(
        "unused_variable.py",
        ("--ignore", "F841"),
        (),
        id="ignored_rule_zero_diagnostics",
    ),
    pytest.param(
        "long_line.py",
        ("--extend-select", "E501"),
        ("E501",),
        id="enabled_rule_one_diagnostic",
    ),
]


@pytest.fixture(name="failure_samples")
def fixture_failure_samples(tmp_path: Path) -> Path:
    """Provide the failure samples fixture."""
    original = Path(__file__).resolve().parents[1] / "failures"
    destination = tmp_path / "samples"
    shutil.copytree(original, destination)
    return destination


@pytest.fixture(name="ruff_executable")
def fixture_ruff_executable() -> str:
    """Provide the ruff executable fixture."""
    executable = shutil.which("ruff")
    assert executable is not None, "Install external Ruff for integration tests"
    return executable


def _run(directory: Path, arguments: list[str]) -> subprocess.CompletedProcess[str]:
    """Implement the  run helper."""
    return subprocess.run(
        arguments,
        cwd=directory,
        capture_output=True,
        text=True,
        encoding=TEXT_ENCODING,
        env={**os.environ, "PYTHONIOENCODING": TEXT_ENCODING},
        check=False,
    )


def _inspect(
    directory: Path, ruff_executable: str, target: str, options: tuple[str, ...] = ()
) -> tuple[list[dict[str, object]], subprocess.CompletedProcess[str], ET.Element]:
    """Use Ruff itself as the independent reference for the same caller options."""
    reference = _run(
        directory,
        [
            ruff_executable,
            "check",
            target,
            "--isolated",
            *options,
            "--no-fix",
            "--no-fix-only",
            "--output-format",
            "json",
        ],
    )
    assert reference.returncode in (0, 1), reference.stderr
    completed = _run(
        directory,
        [
            sys.executable,
            "-m",
            "devdull.wruff",
            target,
            "--isolated",
            *options,
        ],
    )
    assert completed.returncode == reference.returncode, completed.stderr
    report = ET.parse(directory / "TEST-wruff.xml").getroot()
    diagnostics: list[dict[str, object]] = json.loads(reference.stdout)
    return diagnostics, completed, report


@pytest.mark.parametrize("filename,options,expected_codes", SAMPLE_CASES)
def test_failure_sample_detection(  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
    tmp_path: Path,
    failure_samples: Path,
    ruff_executable: str,
    filename: str,
    options: tuple[str, ...],
    expected_codes: tuple[str, ...],
) -> None:
    """Test failure sample detection."""
    source = failure_samples / filename
    original = source.read_bytes()
    diagnostics, completed, report = _inspect(
        tmp_path, ruff_executable, f"samples/{filename}", options
    )
    assert Counter(d["code"] for d in diagnostics) == Counter(expected_codes)
    assert completed.returncode == int(bool(expected_codes))
    assert report.attrib == {
        "tests": "1",
        "failures": str(int(bool(expected_codes))),
        "errors": "0",
        "skipped": "0",
    }
    case = report.find(".//testcase")
    assert case is not None
    assert case.get("name") == f"samples/{filename}"
    status = "FAILED" if expected_codes else "PASSED"
    assert f"{source.resolve()} {status} [100%]" in completed.stdout
    if expected_codes:
        assert len(case.findall("failure")) == 1
        assert json.loads(case.findtext("failure", "")) == diagnostics
        summary = completed.stdout.split("short test summary info", 1)[1]
        for diagnostic in diagnostics:
            message = diagnostic["message"]
            assert isinstance(message, str) and message in summary
    else:
        assert len(case) == 0
        assert "FAILURES" not in completed.stdout
    assert source.read_bytes() == original


def test_mixed_failure_directory_reports_files_and_diagnostics_separately(
    tmp_path: Path, failure_samples: Path, ruff_executable: str
) -> None:
    """Test mixed failure directory reports files and diagnostics separately."""
    originals = {path: path.read_bytes() for path in failure_samples.glob("*.py")}
    diagnostics, completed, report = _inspect(tmp_path, ruff_executable, "samples")
    assert completed.returncode == 1
    assert len(diagnostics) == 15
    assert report.attrib == {
        "tests": "13",
        "failures": "11",
        "errors": "0",
        "skipped": "0",
    }
    reference = defaultdict(list)
    for diagnostic in diagnostics:
        filename = diagnostic["filename"]
        assert isinstance(filename, str)
        reference[Path(filename).name].append(diagnostic)
    cases = report.findall(".//testcase")
    assert {case.get("name") for case in cases} == {
        f"samples/{name}" for name in EXPECTED_CODES
    }
    for case in cases:
        filename = Path(case.attrib["file"]).name
        expected = reference[filename]
        assert Counter(d["code"] for d in expected) == Counter(EXPECTED_CODES[filename])
        if expected:
            assert len(case.findall("failure")) == 1
            assert json.loads(case.findtext("failure", "")) == expected
        else:
            assert len(case) == 0
    assert "13 files, 15 diagnostics" in completed.stdout
    assert "11 failed, 2 passed" in completed.stdout
    assert all(path.read_bytes() == content for path, content in originals.items())
