"""Tests for wpysentry."""

import json
import subprocess
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Protocol

import pytest
from devdull.common.precommit import PRE_COMMIT_PATHS_ENV
from devdull.wpysentry.cli import _selected_projects, main
from devdull.wpysentry.workspace import (
    project_directories,
    resolve_workspace_selection,
)
from pytest_subprocess import FakeProcess

pytestmark = pytest.mark.unit


class AuditResponse(Protocol):  # pylint: disable=too-many-locals,too-few-public-methods
    """Install a fake backend response and return the recorded commands."""

    def __call__(
        self, report: dict[str, object] | None, status: int = 0, stderr: str = ""
    ) -> list[list[str]]: ...


@pytest.fixture(name="audit_response")
def fixture_audit_response(monkeypatch: pytest.MonkeyPatch) -> AuditResponse:
    """Provide the audit response fixture."""
    calls: list[list[str]] = []

    def install(
        report: dict[str, object] | None, status: int = 0, stderr: str = ""
    ) -> list[list[str]]:
        """Implement the install helper."""

        def run(
            arguments: list[str], **_kwargs: object
        ) -> subprocess.CompletedProcess[str]:
            """Implement the run helper."""
            calls.append(arguments)
            output = Path(arguments[arguments.index("--output") + 1])
            if report is not None:
                output.write_text(json.dumps(report), encoding="utf-8")
            return subprocess.CompletedProcess(
                arguments, status, stdout="", stderr=stderr
            )

        monkeypatch.setattr("devdull.pytest.pytest.subprocess.run", run)
        return calls

    return install


def _clean() -> dict[str, object]:
    """Implement the  clean helper."""
    return {
        "total_packages": 1,
        "vulnerabilities": [],
        "maintenance_issues": [],
        "partial": False,
        "failed_sources": [],
        "warnings": [],
        "failing": None,
    }


def test_passing_audit_and_config(
    tmp_path: Path, audit_response: AuditResponse, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test passing audit and config."""
    project = tmp_path / "project"
    project.mkdir()
    config = tmp_path / "pysentry.toml"
    config.write_text("[defaults]\nfail_on = 'high'\n")
    output = tmp_path / "TEST-pysentry.xml"
    calls = audit_response(_clean())
    assert main(["-c", str(config), "-o", str(output), str(project)]) == 0
    assert "--config" in calls[0] and str(config) in calls[0]
    terminal = capsys.readouterr().out
    assert f"discovered testpaths: {project.resolve()}" in terminal
    assert "pysentry-rs [json]" in terminal
    assert "collected 1 projects" in terminal
    assert ET.parse(output).getroot().attrib["failures"] == "0"


@pytest.mark.parametrize(
    "lock_name",
    ["uv.lock", "pip.lock", "Pipfile.lock", "poetry.lock", "pylock.example.toml"],
)
def test_lockfiles_identify_a_python_project(tmp_path: Path, lock_name: str) -> None:
    """Test lockfiles identify a python project."""
    (tmp_path / lock_name).write_text("{}\n", encoding="utf-8")

    assert project_directories(tmp_path) == [tmp_path]


def test_vulnerable_project_includes_original_audit(
    tmp_path: Path, audit_response: AuditResponse
) -> None:
    """Test vulnerable project includes original audit."""
    fixture = Path(__file__).resolve().parents[1] / "failures" / "vulnerable.json"
    audit_response(json.loads(fixture.read_text()), status=1)
    output = tmp_path / "TEST-pysentry.xml"
    assert main(["-o", str(output), str(tmp_path)]) == 1
    failure = ET.parse(output).getroot().find(".//testcase/failure")
    assert failure is not None
    assert failure.get("type") == "PySentryViolation"
    assert failure.text is not None
    assert (
        json.loads(failure.text)[0]["audit"]["vulnerabilities"][0]["id"] == "TEST-0001"
    )


def test_below_threshold_findings_remain_passing(
    tmp_path: Path, audit_response: AuditResponse, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test below threshold findings remain passing."""
    report = _clean()
    report["vulnerabilities"] = [{"id": "TEST-0002", "severity": "low"}]
    audit_response(report)
    output = tmp_path / "TEST-pysentry.xml"
    assert main(["-o", str(output), str(tmp_path)]) == 0
    captured = capsys.readouterr()
    assert "below the configured failure threshold" in captured.out
    assert "TEST-0002" in captured.out
    assert ET.parse(output).getroot().attrib["failures"] == "0"
    warning_output = ET.parse(output).getroot().findtext(".//testcase/system-out", "")
    assert "below the configured failure threshold" in warning_output
    assert "TEST-0002" in warning_output


@pytest.mark.parametrize("status", [0, 2])
def test_partial_audit_never_passes(
    tmp_path: Path,
    audit_response: AuditResponse,
    capsys: pytest.CaptureFixture[str],
    status: int,
) -> None:
    """Test partial audit never passes."""
    report = _clean()
    report["partial"] = True
    report["failed_sources"] = ["example-source"]
    audit_response(report, status=status)
    output = tmp_path / "TEST-pysentry.xml"
    assert main(["-o", str(output), str(tmp_path)]) == 2
    assert "incomplete" in capsys.readouterr().err
    root = ET.parse(output).getroot()
    assert root.find(".//testcase/error") is not None
    assert root.find(".//testcase/skipped") is not None


def test_missing_report_is_tool_error(
    tmp_path: Path, audit_response: AuditResponse
) -> None:
    """Test missing report is tool error."""
    audit_response(None)
    output = tmp_path / "TEST-pysentry.xml"
    assert main(["-o", str(output), str(tmp_path)]) == 2
    assert ET.parse(output).getroot().find(".//testcase/error") is not None


def test_version_combines_wrapper_and_path_pysentry(
    capsys: pytest.CaptureFixture[str], fp: FakeProcess
) -> None:
    """Test version combines wrapper and path pysentry."""
    fp.register(["pysentry-rs", "--version"], stdout="pysentry 0.5.9\n")
    assert main(["--version"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["name"] == "wpysentry"
    assert output["version"]
    assert output["backends"]["pysentry-rs"] == "0.5.9"


def test_native_warnings_are_retained_in_cli_and_junit(
    tmp_path: Path, audit_response: AuditResponse, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test native warnings are retained in cli and junit."""
    report = _clean()
    report["warnings"] = ["Optional advisory source unavailable"]
    audit_response(report)
    output = tmp_path / "TEST-pysentry.xml"
    assert main(["-o", str(output), str(tmp_path)]) == 0
    captured = capsys.readouterr()
    assert "warnings summary" in captured.out
    assert "Optional advisory source unavailable" in captured.out
    root = ET.parse(output).getroot()
    assert root.get("failures") == root.get("errors") == "0"
    assert "Optional advisory source unavailable" in root.findtext(".//system-out", "")


def test_subprojects_get_independent_junit_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test subprojects get independent junit results."""
    for name in ("good", "findings", "incomplete", ".venv/ignored", "build/ignored"):
        folder = tmp_path / name
        folder.mkdir(parents=True)
        (folder / "pyproject.toml").write_text("[project]\nname = 'fixture'\n")

    def run(
        arguments: list[str], *, cwd: Path, **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Implement the run helper."""
        project = cwd.name
        assert Path(arguments[-1]) == cwd
        report = _clean()
        status = 0
        if project == "findings":
            report["vulnerabilities"] = [{"id": "TEST-0001", "severity": "high"}]
            status = 1
        if project == "incomplete":
            report["partial"] = True
        output = Path(arguments[arguments.index("--output") + 1])
        output.write_text(json.dumps(report), encoding="utf-8")
        return subprocess.CompletedProcess(arguments, status, stdout="", stderr="")

    monkeypatch.setattr("devdull.pytest.pytest.subprocess.run", run)
    output = tmp_path / "TEST-pysentry.xml"
    assert main([str(tmp_path), "-o", str(output)]) == 2
    messages = capsys.readouterr()
    assert "collected 3 projects" in messages.out
    assert "good PASSED" in messages.out
    assert "findings FAILED" in messages.out
    assert "incomplete SKIPPED" in messages.out
    root = ET.parse(output).getroot()
    assert root.attrib == {"tests": "4", "failures": "1", "errors": "1", "skipped": "1"}


def test_empty_workspace_lock_passes(
    tmp_path: Path, audit_response: AuditResponse
) -> None:
    """Report the workspace root when uv omits the empty package list."""
    (tmp_path / "pyproject.toml").write_text("[tool.uv.workspace]\nmembers = []\n")
    (tmp_path / "uv.lock").write_text(
        'version = 1\nrevision = 5\nrequires-python = ">=3.14"\n'
    )
    output = tmp_path / "TEST-pysentry.xml"
    audit_response({**_clean(), "total_packages": 0})

    assert main([str(tmp_path), "-o", str(output)]) == 0

    root = ET.parse(output).getroot()
    assert root.attrib == {"tests": "1", "failures": "0", "errors": "0", "skipped": "0"}


def test_workspace_members_use_separate_lock_scopes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test workspace members use separate lock scopes."""
    (tmp_path / "pyproject.toml").write_text(
        '[tool.uv.workspace]\nmembers = ["apps/*"]\n'
    )
    for name in ("api", "worker"):
        folder = tmp_path / "apps" / name
        folder.mkdir(parents=True)
        (folder / "pyproject.toml").write_text(f"[project]\nname = '{name}'\n")
    (tmp_path / "uv.lock").write_text(
        "version = 1\n"
        '[manifest]\nmembers = ["api", "worker"]\n'
        '[manifest.dependency-groups]\ndev = [{name = "pytest"}]\n'
        '[[package]]\nname = "api"\nversion = "1"\n'
        'source = {editable = "apps/api"}\n'
        'dependencies = [{name = "requests"}]\n'
        '[[package]]\nname = "worker"\nversion = "1"\n'
        'source = {editable = "apps/worker"}\n'
        'dependencies = [{name = "click"}]\n'
        '[[package]]\nname = "pytest"\nversion = "1"\n'
        '[[package]]\nname = "requests"\nversion = "1"\n'
        'dependencies = [{name = "urllib3"}]\n'
        '[[package]]\nname = "urllib3"\nversion = "1"\n'
        '[[package]]\nname = "click"\nversion = "1"\n'
    )
    observed: dict[Path, set[str]] = {}

    def run(
        arguments: list[str], *, cwd: Path, **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Implement the run helper."""
        staged = Path(arguments[-1])
        lock = tomllib.loads((staged / "uv.lock").read_text())
        observed[cwd] = {package["name"] for package in lock["package"]}
        output = Path(arguments[arguments.index("--output") + 1])
        output.write_text(json.dumps(_clean()), encoding="utf-8")
        return subprocess.CompletedProcess(arguments, 0, stdout="", stderr="")

    monkeypatch.setattr("devdull.pytest.pytest.subprocess.run", run)
    output = tmp_path / "TEST-pysentry.xml"
    assert main([str(tmp_path), "-o", str(output)]) == 0
    assert observed == {
        tmp_path: {"pytest"},
        tmp_path / "apps/api": {"api", "requests", "urllib3"},
        tmp_path / "apps/worker": {"worker", "click"},
    }
    assert ET.parse(output).getroot().attrib["tests"] == "3"


def test_precommit_member_path_resolves_to_workspace_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test changed member manifests retain the root workspace lock scope."""
    (tmp_path / "pyproject.toml").write_text(
        '[tool.uv.workspace]\nmembers = ["packages/*"]\n', encoding="utf-8"
    )
    (tmp_path / "uv.lock").write_text(
        "version = 1\n"
        '[manifest]\nmembers = ["member"]\n'
        '[[package]]\nname = "member"\nversion = "1"\n'
        'source = {editable = "packages/member"}\n',
        encoding="utf-8",
    )
    member = tmp_path / "packages" / "member"
    member.mkdir(parents=True)
    manifest = member / "pyproject.toml"
    manifest.write_text('[project]\nname = "member"\n', encoding="utf-8")
    observed: list[tuple[Path, bool]] = []

    selection = resolve_workspace_selection(manifest)
    assert selection.root == tmp_path
    assert selection.project == member

    def run(
        arguments: list[str], *, cwd: Path, **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Capture the scoped project and staged lockfile."""
        staged = Path(arguments[-1])
        observed.append((cwd, (staged / "uv.lock").is_file()))
        output = Path(arguments[arguments.index("--output") + 1])
        output.write_text(json.dumps(_clean()), encoding="utf-8")
        return subprocess.CompletedProcess(arguments, 0, stdout="", stderr="")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(
        PRE_COMMIT_PATHS_ENV,
        json.dumps([str(manifest), str(tmp_path / "pyproject.toml")]),
    )
    monkeypatch.setattr("devdull.pytest.pytest.subprocess.run", run)
    output = tmp_path / "TEST-pysentry.xml"

    assert main(["--pre-commit", "-o", str(output)]) == 0
    assert observed == [(tmp_path, True), (member, True)]


def test_precommit_projects_keep_workspace_root_first(tmp_path: Path) -> None:
    """Test precommit audit paths keep full-workspace discovery ordering."""
    (tmp_path / "pyproject.toml").write_text(
        '[tool.uv.workspace]\nmembers = ["packages/*"]\n', encoding="utf-8"
    )
    (tmp_path / "uv.lock").write_text("", encoding="utf-8")
    members = []
    for name in ("zeta", "alpha"):
        member = tmp_path / "packages" / name
        member.mkdir(parents=True)
        manifest = member / "pyproject.toml"
        manifest.write_text(f'[project]\\nname = "{name}"\\n', encoding="utf-8")
        members.append(manifest)

    assert _selected_projects(
        [str(members[0]), str(tmp_path / "pyproject.toml"), str(members[1])]
    ) == [str(tmp_path)]

    assert _selected_projects(
        [str(tmp_path / "pyproject.toml"), str(tmp_path / "uv.lock")]
    ) == [str(tmp_path)]
