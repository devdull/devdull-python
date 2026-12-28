"""Measure completed file audits against a stable project inventory."""

import os
import xml.etree.ElementTree as ET  # nosec B405: trusted local JUnit reports
from dataclasses import dataclass, field
from pathlib import Path

from devdull.orchestrator.discovery import Capability

IGNORED_DIRECTORIES = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "env",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".cache",
        ".tox",
        ".nox",
        ".terraform",
        "build",
        "dist",
        "htmlcov",
    }
)
IGNORED_FILES = frozenset({"coverage.xml", ".coverage"})


def _signature(path: Path) -> tuple[int, int, int] | None:
    try:
        stat = path.stat()
        return stat.st_mtime_ns, stat.st_size, stat.st_ino
    except OSError:
        return None


def project_files(root: Path, excluded: set[Path]) -> set[Path]:
    """Inventory regular files without following symlinks or generated outputs."""
    sources = set()

    def failed(error: OSError) -> None:
        raise error

    for directory, children, files in os.walk(root, onerror=failed):
        parent = Path(directory)
        children[:] = [
            name
            for name in children
            if name not in IGNORED_DIRECTORIES
            and not name.startswith(".venv")
            and not name.endswith(".egg-info")
            and not (parent / name).is_symlink()
            and (parent / name) not in excluded
            and not (parent / name / "pyvenv.cfg").is_file()
        ]
        for name in files:
            path = parent / name
            if path in excluded or path.is_symlink() or not path.is_file():
                continue
            if (
                name in IGNORED_FILES
                or name.startswith(".coverage.")
                or name.endswith((".pyc", ".pyo"))
                or (name.startswith("TEST-") and name.endswith(".xml"))
            ):
                continue
            sources.add(path)
    return sources


@dataclass
class ProjectCoverage:
    """Read fresh JUnit reports; skipped and tooling-error cases are not coverage."""

    root: Path
    files: set[Path]
    reports: dict[int, Path]
    previous: dict[int, tuple[int, int, int] | None]
    labels: dict[int, str] = field(default_factory=dict)
    output_dir: Path | None = None

    @classmethod
    def create(
        cls,
        capabilities: list[Capability],
        output_dir: Path | None,
        summary: Path | None,
    ) -> "ProjectCoverage":
        """Snapshot project files and report identities before starting any tools."""
        root = Path.cwd().resolve()
        reports = {
            index: (output_dir or root) / capability.tool.report_filename
            for index, capability in enumerate(capabilities)
            if capability.tool and capability.tool.report_filename
        }
        excluded = set(reports.values())
        if output_dir and output_dir != root:
            excluded.add(output_dir)
        if summary:
            excluded.add(summary.resolve())
        return cls(
            root,
            project_files(root, excluded),
            reports,
            {index: _signature(path) for index, path in reports.items()},
            output_dir=output_dir,
        )

    def record(self, index: int) -> None:
        """Count unique completed file cases, including files with lint findings."""
        self.labels[index] = "N/A"
        report = self.reports.get(index)
        if report is None or not self.has_fresh_report(index):
            return
        try:
            cases = ET.parse(report).getroot().iter("testcase")  # nosec B314
            covered = set()
            project_audit = False
            for case in cases:
                filename = case.get("file")
                if (
                    not filename
                    or case.find("skipped") is not None
                    or case.find("error") is not None
                ):
                    continue
                path = (self.root / filename).resolve()
                if path in self.files:
                    covered.add(path)
                elif path.is_dir():
                    project_audit = True
        except (OSError, ET.ParseError, ValueError):
            return
        if project_audit and not covered:
            self.labels[index] = "N/A (project audit)"
            return
        percentage = len(covered) * 100 / len(self.files) if self.files else 0.0
        self.labels[index] = f"{len(covered)}/{len(self.files)} [{percentage:.1f}%]"

    def has_fresh_report(self, index: int) -> bool:
        """Return whether the current run replaced or wrote its registered report."""
        path = self.reports.get(index)
        if path is None:
            return False
        signature = _signature(path)
        return signature is not None and signature != self.previous[index]
