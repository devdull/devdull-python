"""Check audit completeness and error handling without external processes."""

import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import TypedDict

import pytest
from devdull.wterraform.cli import main
from devdull.wterraform.discovery import discover

pytestmark = pytest.mark.unit


class Responses(TypedDict, total=False):
    """Backend responses configured by each fixture consumer."""

    fmt: tuple[int, str, str]
    lint: object
    lint_status: int


Commands = tuple[list[tuple[list[str], dict[str, object]]], Responses]


@pytest.fixture(name="commands")
def fixture_commands(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Commands:
    """Fixture that sets up command interception and responses for testing."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("devdull.wterraform.runner.shutil.which", lambda name: name)
    monkeypatch.setattr(
        "devdull.wterraform.cli.tool_versions", lambda: "Terraform test + TFLint test"
    )
    calls: list[tuple[list[str], dict[str, object]]] = []
    responses: Responses = {}

    def run(arguments: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        """Intercept command execution and return predefined responses."""
        calls.append((arguments, kwargs))
        if arguments[0] == "terraform":
            status, stdout, stderr = responses.get("fmt", (0, "", ""))
        else:
            payload = responses.get("lint", {"issues": [], "errors": []})
            stdout = json.dumps(payload) if not isinstance(payload, str) else payload
            status, stderr = responses.get("lint_status", 0), ""
        return subprocess.CompletedProcess(arguments, status, stdout, stderr)

    monkeypatch.setattr("devdull.wterraform.runner.subprocess.run", run)
    return calls, responses


def issue(filename: str = "main.tf") -> dict[str, object]:
    """Generate a sample lint issue for testing."""
    return {
        "rule": {"name": "terraform_unused_declarations", "severity": "warning"},
        "message": "unused variable",
        "range": {
            "filename": filename,
            "start": {"line": 2, "column": 1},
            "end": {"line": 2, "column": 10},
        },
    }


def test_combines_formatting_and_lint_findings_in_one_file_case(
    tmp_path: Path, commands: Commands, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test that formatting and lint findings are combined in one file case."""
    calls, responses = commands
    source = tmp_path / "main.tf"
    source.write_text('variable "unused" {}\n')
    (tmp_path / "passing.tfvars").write_text('unused = "hello"\n')
    responses["fmt"] = (3, "formatting diff", "")
    responses["lint"] = {"issues": [issue()], "errors": []}
    responses["lint_status"] = 2
    assert main([]) == 1
    root = ET.parse("TEST-wterraform.xml").getroot()
    case = root.find(".//testcase[@name='main.tf']")
    assert case is not None
    assert len(case.findall("failure")) == 1
    diagnostics = json.loads(case.findtext("failure", ""))
    assert [item["code"] for item in diagnostics] == [
        "terraform-fmt",
        "terraform_unused_declarations",
    ]
    assert diagnostics[1]["raw"] == issue()
    assert source.read_text() == 'variable "unused" {}\n'
    assert root.get("tests") == "2"
    assert len([args for args, _ in calls if args[0] == "tflint"]) == 2
    output = capsys.readouterr().out
    assert "FAILURES" in output
    assert "Terraform test + TFLint test" in output
    assert "terraform + tflint [format]" in output
    assert "terraform + tflint [lint]" in output
    assert "formatting diff" in output
    assert "unused variable" in output


def test_explicit_file_includes_context_and_checks_variable_scenarios(
    tmp_path: Path, commands: Commands
) -> None:
    """Test that specifying an explicit file includes the correct context and checks
    variable scenarios."""
    calls, _ = commands
    module = tmp_path / "folder with spaces"
    module.mkdir()
    for name in ("main.tf", "extra.tf", "first.tfvars", "second.tfvar"):
        (module / name).write_text("value = 1\n")
    config = tmp_path / "custom.hcl"
    config.write_text("config {}\n")
    assert main([str(module / "main.tf"), "-c", str(config)]) == 0
    assert ET.parse("TEST-wterraform.xml").getroot().get("tests") == "4"
    lint_calls = [(args, options) for args, options in calls if args[0] == "tflint"]
    assert len(lint_calls) == 3
    assert all(f"--config={config}" in args for args, _ in lint_calls)
    assert all(options["cwd"] == module for _, options in lint_calls)
    assert all(
        "--call-module-type=none" in args and "--fix" not in args
        for args, _ in lint_calls
    )
    format_calls = [args for args, _ in calls if args[0] == "terraform"]
    assert all("-check" in args and "-write=false" in args for args in format_calls)
    stdin_call = next(
        options for args, options in calls if args[0] == "terraform" and args[-1] == "-"
    )
    assert stdin_call["input"] == "value = 1\n"


def test_discovery_is_recursive_deduplicated_and_excludes_downloaded_modules(
    tmp_path: Path
) -> None:
    """Test that file discovery is recursive, deduplicated, and excludes downloaded
    modules."""
    (tmp_path / "main.tf").write_text("")
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "inputs.tfvars").write_text("")
    ignored = tmp_path / ".terraform"
    ignored.mkdir()
    (ignored / "downloaded.tf").write_text("")
    (tmp_path / "state.tfstate").write_text("")
    found = discover([str(tmp_path), str(tmp_path / "main.tf")])
    assert found == sorted([tmp_path / "main.tf", nested / "inputs.tfvars"])


@pytest.mark.parametrize(
    "payload",
    [
        "bad JSON",
        [],
        {"issues": []},
        {"issues": [{}], "errors": []},
        {"issues": [], "errors": [{"message": "Plugin unavailable"}]},
        {
            "issues": [],
            "errors": [
                {
                    "message": "Invalid config",
                    "range": {
                        "filename": ".tflint.hcl",
                        "start": {"line": 1, "column": 1},
                    },
                }
            ],
        },
    ],
)
def test_incomplete_lint_results_are_tool_errors_and_unchecked_files_skipped(
    tmp_path: Path, commands: Commands, payload: object
) -> None:
    """Test that incomplete lint results are treated as tool errors and unchecked
    files are marked as skipped."""
    _, responses = commands
    (tmp_path / "main.tf").write_text("value = 1\n")
    responses["lint"] = payload
    assert main([]) == 2
    root = ET.parse("TEST-wterraform.xml").getroot()
    assert root.get("errors") == "1"
    assert root.find(".//testcase[@name='main.tf']/skipped") is not None


def test_source_syntax_errors_are_file_failures_from_both_tools(
    tmp_path: Path, commands: Commands
) -> None:
    """Test that source syntax errors are reported as file failures from both formatting
    and linting tools."""
    _, responses = commands
    (tmp_path / "main.tf").write_text('variable "broken" {\n')
    responses["fmt"] = (2, "", "Error: Unclosed block\n  on main.tf line 1\n")
    error = {"message": "Unclosed block", "range": issue()["range"]}
    responses["lint"] = {"issues": [], "errors": [error]}
    responses["lint_status"] = 1
    assert main([]) == 1
    root = ET.parse("TEST-wterraform.xml").getroot()
    assert root.get("errors") == "0"
    diagnostics = json.loads(root.findtext(".//failure", ""))
    assert {item["code"] for item in diagnostics} == {
        "terraform-syntax",
        "tflint-error",
    }


@pytest.mark.parametrize("missing", ["terraform", "tflint"])
def test_missing_binary_keeps_the_inventory_in_the_error_report(  # pylint: disable=unused-argument
    tmp_path: Path, commands: Commands, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    """Test that missing binaries are reported as errors and the inventory is kept in
    the error report."""
    (tmp_path / "main.tf").write_text("value = 1\n")
    monkeypatch.setattr(
        "devdull.wterraform.runner.shutil.which",
        lambda name: None if name == missing else name,
    )
    assert main([]) == 2
    root = ET.parse("TEST-wterraform.xml").getroot()
    assert root.get("skipped") == "1"
    assert missing in root.findtext(".//error", "")


def test_unknown_native_failure_is_not_marked_as_a_source_violation(
    tmp_path: Path, commands: Commands
) -> None:
    """Test unknown native failures are not marked as source violations."""
    _, responses = commands
    (tmp_path / "main.tf").write_text("value = 1\n")
    responses["fmt"] = (2, "", "Failed to read file")
    assert main([]) == 2
    assert ET.parse("TEST-wterraform.xml").getroot().get("failures") == "0"


def test_json_inputs_are_audited_without_terraform_fmt(
    tmp_path: Path, commands: Commands
) -> None:
    """Test that JSON input files are audited without requiring terraform fmt."""
    calls, _ = commands
    (tmp_path / "main.tf.json").write_text("{}\n")
    (tmp_path / "example.tfvars.json").write_text("{}\n")
    assert main([]) == 0
    assert all(args[0] == "tflint" for args, _ in calls)
    assert ET.parse("TEST-wterraform.xml").getroot().get("tests") == "2"


@pytest.mark.usefixtures("tmp_path")
def test_empty_scan_and_unsupported_or_missing_paths(commands: Commands) -> None:  # pylint: disable=unused-argument
    """Test that empty scans and unsupported or missing paths are handled correctly."""
    calls, _ = commands
    assert main([]) == 0
    assert not calls
    assert ET.parse("TEST-wterraform.xml").getroot().get("tests") == "0"
    assert main(["not-found.tf"]) == 2


def test_missing_configuration_keeps_file_inventory(  # pylint: disable=unused-argument
    tmp_path: Path, commands: Commands
) -> None:
    """Test that missing configuration files result in skipped inventory entries."""
    (tmp_path / "main.tf").write_text("value = 1\n")
    assert main(["-c", "missing.hcl"]) == 2
    assert ET.parse("TEST-wterraform.xml").getroot().get("skipped") == "1"
