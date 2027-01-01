"""Exercise each public wrapper's CLI/JUnit boundary with controlled scan results."""

import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from importlib import import_module
from pathlib import Path

import pytest
from devdull.pytest import FileScanResult

pytestmark = pytest.mark.integration
WRAPPERS = (
    "wruff",
    "wyamllint",
    "wtomllint",
    "wbandit",
    "wpylint",
    "wmypy",
    "wpymarkdown",
    "wcodespell",
    "wpysentry",
    "wterraform",
    "wcheckov",
    "wjson",
)
BACKENDS = {
    "wruff": "ruff",
    "wyamllint": "yamllint",
    "wtomllint": "tomllint",
    "wbandit": "bandit",
    "wpylint": "pylint",
    "wmypy": "mypy",
    "wpymarkdown": "pymarkdownlnt",
    "wcodespell": "codespell",
    "wpysentry": "pysentry-rs",
    "wterraform": "terraform + tflint",
    "wcheckov": "checkov",
    "wjson": "json",
}


@pytest.mark.parametrize("wrapper", ("wruff", "wbandit", "wpylint"))
@pytest.mark.parametrize("custom_folders", (False, True))
@pytest.mark.parametrize(
    "platform,platform_files",
    [
        (None, {".github/action.py", "nested/.github/check.py"}),
        ("azure-devops", {".azure-pipelines/check.py", ".azuredevops/check.py"}),
        ("GitLab", {".gitlab/check.py"}),
        ("circleci", {".circleci/check.py"}),
    ],
)
def test_python_discovery_keeps_selected_platform_dirs_and_skips_dot_prefixed_sources(  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-statements,line-too-long
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    wrapper: str,
    custom_folders: bool,
    platform: str | None,
    platform_files: set[str],
) -> None:
    """Test python discovery keeps selected platform dirs and skips dot prefixed
    sources."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DEVDULL_PLATFORM", raising=False)
    if custom_folders:
        Path("pyproject.toml").write_text(
            '[tool.devdull.discovery]\ninclude-folders = [".platform-config"]\n',
            encoding="utf-8",
        )
    filenames = (
        "source.py",
        ".hidden.py",
        ".github/action.py",
        ".azure-pipelines/check.py",
        ".azuredevops/check.py",
        ".gitlab/check.py",
        ".circleci/check.py",
        ".github/.hidden.py",
        ".github/.cache/generated.py",
        ".github-local/source.py",
        ".local/source.py",
        "nested/.github/check.py",
        "nested/.hidden/source.py",
        ".git/hooks/check.py",
        ".platform-config/check.py",
        ".platform-config/.hidden.py",
        ".platform-config-local/source.py",
    )
    for filename in filenames:
        source = tmp_path / filename
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text('"""Example source."""\n\nVALUE = 1\n', encoding="utf-8")

    module = import_module(f"devdull.{wrapper}.cli")
    args = ["--platform", platform] if platform else []
    assert module.main(["-o", "report.xml", *args, "."]) == 0
    expected = {"source.py", *platform_files}
    if custom_folders:
        expected.add(".platform-config/check.py")
    assert {
        case.attrib["file"]
        for case in ET.parse("report.xml").findall(".//testcase")
        if case.attrib["file"].endswith(".py")
    } == expected


def test_controller_forwards_resolved_folders_to_python_wrappers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test controller forwards resolved folders to python wrappers."""
    monkeypatch.setenv("DEVDULL_PLATFORM", "github")
    (tmp_path / "pyproject.toml").write_text(
        '[tool.devdull.discovery]\ninclude-folders = [".platform-config"]\n',
        encoding="utf-8",
    )
    expected = {
        ".azure-pipelines/check.py",
        ".azuredevops/check.py",
        ".platform-config/check.py",
    }
    for filename in sorted({".github/action.py", *expected}):
        source = tmp_path / filename
        source.parent.mkdir()
        source.write_text('"""Example source."""\n\nVALUE = 1\n', encoding="utf-8")

    wrappers = ("wruff", "wbandit", "wpylint")
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "devdull.orchestrator",
            "--check",
            "--platform",
            "Azure DevOps",
            *wrappers,
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert completed.stdout.count("platform config: azure_devops") == len(wrappers)
    for wrapper in wrappers:
        report = tmp_path / f"TEST-{wrapper.removeprefix('w')}.xml"
        cases = ET.parse(report).findall(".//testcase")
        assert {
            case.attrib["file"] for case in cases if case.attrib["file"].endswith(".py")
        } == expected


@pytest.mark.parametrize("wrapper", WRAPPERS)
@pytest.mark.parametrize(
    "outcome,expected",
    [
        ("clean", {"tests": "2", "failures": "0", "errors": "0", "skipped": "0"}),
        ("findings", {"tests": "2", "failures": "1", "errors": "0", "skipped": "0"}),
        ("incomplete", {"tests": "3", "failures": "0", "errors": "1", "skipped": "2"}),
        ("mixed", {"tests": "3", "failures": "1", "errors": "1", "skipped": "1"}),
    ],
)
def test_all_wrapper_cli_and_junit_outcomes_agree(  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals,too-many-statements,line-too-long
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    wrapper: str,
    outcome: str,
    expected: dict[str, str],
) -> None:
    """Test all wrapper cli and junit outcomes agree."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NO_COLOR", "1")
    module = import_module(f"devdull.{wrapper}.cli")
    if wrapper == "wruff":
        monkeypatch.setattr("devdull.wruff.session.ruff_version", lambda: "ruff test")
    if wrapper == "wcheckov":
        monkeypatch.setattr(module, "tool_version", lambda: "checkov test")
    if wrapper == "wterraform":
        monkeypatch.setattr(
            module, "tool_versions", lambda: "Terraform test + TFLint test"
        )
    good, bad = str(tmp_path / "good"), str(tmp_path / "bad")

    def controlled_scan(
        _paths: object, _options: object, result: FileScanResult, *_extra: object
    ) -> None:
        """Implement the controlled scan helper."""
        result.files.extend([good, bad, good])
        if outcome in {"findings", "mixed"}:
            result.diagnostics.extend(
                [
                    {
                        "filename": bad,
                        "code": "TEST1",
                        "message": "first finding",
                        "location": {"row": 1, "column": 1},
                    },
                    {
                        "filename": bad,
                        "code": "TEST2",
                        "message": "second finding",
                        "location": {"row": 2, "column": 3},
                    },
                ]
            )
        if outcome in {"incomplete", "mixed"}:
            raise OSError("Scan could not complete")

    monkeypatch.setattr(module, "scan", controlled_scan)
    output = tmp_path / f"TEST-{wrapper.removeprefix('w')}.xml"
    expected_status = 2 if expected["errors"] == "1" else int(expected["failures"])
    assert module.main(["-o", str(output)]) == expected_status
    captured = capsys.readouterr()
    assert "session starts" in captured.out
    assert "generated JUnit XML file:" in captured.out
    root = ET.parse(output).getroot()
    assert root.attrib == expected
    (suite,) = root.findall("testsuite")
    assert all(suite.get(key) == count for key, count in expected.items())
    cases = suite.findall("testcase")
    assert len(cases) == int(expected["tests"])
    assert len({case.get("name") for case in cases}) == len(cases)
    for tag, count in (
        ("failure", "failures"),
        ("error", "errors"),
        ("skipped", "skipped"),
    ):
        assert len(root.findall(f".//testcase/{tag}")) == int(expected[count])
    if expected["failures"] == "1":
        case = root.find(".//testcase[@name='bad']")
        assert case is not None
        assert len(case.findall("failure")) == 1
        assert case.find("skipped") is None
        assert [item["code"] for item in json.loads(case.findtext("failure", ""))] == [
            "TEST1",
            "TEST2",
        ]
        assert f"{bad} FAILED" in captured.out
        assert "FAILURES" in captured.out
        assert f"short test summary info [{BACKENDS[wrapper]}]" in captured.out
        assert "TEST1: first finding" in captured.out
        assert "TEST2: second finding" in captured.out
    if expected["errors"] == "1":
        assert "ERRORS" in captured.out
        assert "PASSED" not in captured.out
        assert "Scan could not complete" in captured.err
        assert "Scan could not complete" in root.findtext(".//error", "")
        assert root.find(".//testcase[@name='good']/skipped") is not None
        assert f"{good} SKIPPED" in captured.out
    else:
        assert f"{good} PASSED" in captured.out
