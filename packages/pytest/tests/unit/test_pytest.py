import sys
from pathlib import Path

import pytest

from dev.dull.common.pytest import PytestActivityLabels
from dev.dull.pytest import FileScanResult, PytestJUnitReport, print_pytest_summary


pytestmark = pytest.mark.unit


def test_generic_report_requires_concrete_activity_labels():
    with pytest.raises(TypeError, match="abstract"):
        PytestJUnitReport()


def test_summary_marks_incomplete_files_skipped_and_respects_no_color(
    tmp_path, monkeypatch, capsys
):
    class Reporter(PytestJUnitReport):
        COMMAND_NAME = "example"

        @classmethod
        def activity_labels(cls):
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
