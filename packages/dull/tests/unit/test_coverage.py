"""Check project coverage counts without invoking external tools."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from devdull.orchestrator.coverage import ProjectCoverage, project_files

pytestmark = pytest.mark.unit


def test_inventory_excludes_generated_outputs_and_environments(tmp_path: Path) -> None:
    """Test inventory excludes generated outputs and environments."""
    expected = {tmp_path / "app.py", tmp_path / "config.json", tmp_path / "README.md"}
    for path in expected:
        path.touch()
    for name in [
        ".git",
        "build",
        "dist",
        "node_modules",
        ".venv-extra",
        "custom-env",
        "reports",
    ]:
        directory = tmp_path / name
        directory.mkdir()
        (directory / "ignored.txt").touch()
    (tmp_path / "custom-env" / "pyvenv.cfg").touch()
    for name in ["TEST-old.xml", "coverage.xml", ".coverage", "app.pyc", "summary.md"]:
        (tmp_path / name).touch()
    assert (
        project_files(tmp_path, {tmp_path / "reports", tmp_path / "summary.md"})
        == expected
    )


def report(path: Path, cases: list[tuple[str | Path, str | None]]) -> None:
    """Implement the report helper."""
    root = ET.Element("testsuite")
    for filename, status in cases:
        case = ET.SubElement(root, "testcase", file=str(filename))
        if status:
            ET.SubElement(case, status)
    ET.ElementTree(root).write(path)


def test_coverage_counts_unique_passed_and_failed_files_but_not_skips_or_directories(
    tmp_path: Path,
) -> None:
    """Test coverage counts unique passed and failed files but not skips or
    directories."""
    files = {tmp_path / name for name in ["good.py", "bad.py", "skipped.py"]}
    path = tmp_path / "TEST.xml"
    coverage = ProjectCoverage(tmp_path, files, {0: path}, {0: None})
    report(
        path,
        [
            ("good.py", None),
            ("good.py", None),
            ("bad.py", "failure"),
            ("skipped.py", "skipped"),
            (tmp_path.parent / "outside.py", None),
        ],
    )
    coverage.record(0)
    assert coverage.labels[0] == "2/3 [66.7%]"


def test_missing_stale_and_malformed_reports_are_unavailable(tmp_path: Path) -> None:
    """Test missing stale and malformed reports are unavailable."""
    path = tmp_path / "TEST.xml"
    coverage = ProjectCoverage(tmp_path, set(), {0: path}, {0: None})
    coverage.record(0)
    assert coverage.labels[0] == "N/A"
    path.write_text("not xml", encoding="utf-8")
    coverage.record(0)
    assert coverage.labels[0] == "N/A"
    report(path, [("app.py", None)])
    stat = path.stat()
    coverage.previous[0] = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
    coverage.record(0)
    assert coverage.labels[0] == "N/A"


def test_project_audit_does_not_claim_coverage_of_project_files(tmp_path: Path) -> None:
    """Test project audit does not claim coverage of project files."""
    path = tmp_path / "TEST.xml"
    coverage = ProjectCoverage(tmp_path, {tmp_path / "app.py"}, {0: path}, {0: None})
    report(path, [(tmp_path, None)])
    coverage.record(0)
    assert coverage.labels[0] == "1 projects (project audit)"


def test_empty_project_has_zero_coverage_without_division_error(tmp_path: Path) -> None:
    """Test empty project has zero coverage without division error."""
    path = tmp_path / "TEST.xml"
    coverage = ProjectCoverage(tmp_path, set(), {0: path}, {0: None})
    report(path, [])
    coverage.record(0)
    assert coverage.labels[0] == "0/0 [0.0%]"
