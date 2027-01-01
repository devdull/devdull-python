"""Tests for pytest."""

import sys
from pathlib import Path

import pytest
from devdull.common.pytest import PytestActivityLabels
from devdull.pytest import FileScanResult, PytestJUnitReport, print_pytest_summary

pytestmark = pytest.mark.unit


def test_generic_report_requires_concrete_activity_labels() -> None:
    """Test generic report requires concrete activity labels."""
    assert PytestJUnitReport.__abstractmethods__ == {"activity_labels"}


def test_summary_marks_incomplete_files_skipped_and_respects_no_color(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test summary marks incomplete files skipped and respects no color."""

    class Reporter(PytestJUnitReport):
        """Group Reporter checks."""

        COMMAND_NAME = "example"

        @classmethod
        def activity_labels(cls) -> PytestActivityLabels:
            """Implement the activity labels helper."""
            return PytestActivityLabels("Violation", "Error", "tool error")

    source = str(tmp_path / "source.yaml")
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setenv("NO_COLOR", "1")
    print_pytest_summary(
        Reporter, FileScanResult(files=[source]), Path("TEST.xml"), 0.1, "scan failed"
    )
    output = capsys.readouterr().out
    assert f"{source} SKIPPED [100%]" in output
    assert "1 skipped, 1 error" in output
    assert "example: scan failed" in output
    assert "\033[" not in output
