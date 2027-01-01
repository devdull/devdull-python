"""Test scheduling and statuses without child processes."""

import io
import json
import subprocess
import sys
import threading
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Never, ParamSpec, Self

import pytest
from devdull.common import Platform, Tool
from devdull.common.discovery import PlatformScan
from devdull.orchestrator import __version__
from devdull.orchestrator.cli import WORKER_MODULE, main
from devdull.orchestrator.discovery import Capability
from devdull.orchestrator.worker import main as worker_main

pytestmark = pytest.mark.unit


def capability(
    name: str, problem: str = "", *, accepts_platform_scope: bool = False
) -> Capability:
    """Implement the capability helper."""
    return Capability(
        name,
        f"sample-{name}",
        "1.0",
        "/environment",
        Tool(
            name,
            "Sample checks",
            f"sample.{name}:main",
            accepts_platform_scope=accepts_platform_scope,
        ),
        problem,
    )


class FakeProcess:
    """Process double for the controller's context-managed child process."""

    def __init__(self, code: int) -> None:
        self.returncode = code
        self.stdout = io.StringIO()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        self.stdout.close()

    def wait(self) -> int:
        """Return the exit code provided by the test."""
        return self.returncode


P = ParamSpec("P")


def fake_popen(run: Callable[P, int]) -> Callable[P, FakeProcess]:
    """Wrap an exit-code callback in the controller's process double."""

    def launch(*args: P.args, **kwargs: P.kwargs) -> FakeProcess:
        return FakeProcess(run(*args, **kwargs))

    return launch


@pytest.fixture(name="tools")
def fixture_tools(monkeypatch: pytest.MonkeyPatch) -> list[Capability]:
    """Provide the tools fixture."""
    installed = [capability("first"), capability("second")]
    monkeypatch.setattr("devdull.orchestrator.cli.discover", lambda: installed)
    return installed


@pytest.mark.usefixtures("tools")
def test_disabled_tools_are_filtered_from_controller_commands(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Test disabled tools are filtered from controller commands."""
    monkeypatch.chdir(tmp_path)
    Path("pyproject.toml").write_text('[tool.devdull.tools]\nfirst = "disable"\n')
    calls = []

    def run(command: list[str], **_kwargs: object) -> int:
        """Record the invocation and report success."""
        calls.append(command[-1])
        return 0

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["--list", "--json"]) == 0
    assert [item["name"] for item in json.loads(capsys.readouterr().out)["tools"]] == [
        "second"
    ]
    with pytest.raises(SystemExit) as stopped:
        main(["--version"])
    assert stopped.value.code == 0
    assert [item["name"] for item in json.loads(capsys.readouterr().out)["tools"]] == [
        "second"
    ]
    assert main(["--outdated", "--json"]) == 0
    assert [
        item["wrapper"] for item in json.loads(capsys.readouterr().out)["backends"]
    ] == ["second"]
    assert main(["--check", "first"]) == 2
    assert main(["--check"]) == 0
    assert calls == ["second"]


@pytest.mark.usefixtures("tools")
def test_package_run_overrides_selected_modes_and_inherits_the_rest(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Test package run overrides selected modes and inherits the rest."""
    monkeypatch.chdir(tmp_path)
    Path("pyproject.toml").write_text(
        '[tool.devdull.tools]\nfirst = "disable"\nsecond = "disable"\n'
    )
    package = tmp_path / "packages" / "sample"
    package.mkdir(parents=True)
    (package / "pyproject.toml").write_text('[tool.devdull.tools]\nfirst = "warning"\n')
    calls = []

    def run(command: list[str], **kwargs: object) -> int:
        """Implement the run helper."""
        calls.append((command[-1], kwargs["cwd"]))
        return 1

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["--check"]) == 0
    assert "No enabled tools." in capsys.readouterr().out
    assert main(["--check", "--package", "packages/sample"]) == 0
    assert "first WARNING (exit 1" in capsys.readouterr().out
    assert calls == [("first", package)]
    assert Path.cwd() == tmp_path


@pytest.mark.parametrize("code,tag", [(1, "failure"), (2, "error")])
def test_warning_mode_keeps_junit_diagnostics_and_allows_the_run_to_finish(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    monkeypatch: pytest.MonkeyPatch,
    tools: list[Capability],
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    code: int,
    tag: str,
) -> None:
    """Test warning mode keeps junit diagnostics and allows the run to finish."""
    monkeypatch.chdir(tmp_path)
    Path("pyproject.toml").write_text(
        '[tool.devdull.tools]\nfirst = "warning"\n', encoding="utf-8"
    )
    tool = tools[0].tool
    assert tool is not None
    tools[0] = replace(
        tools[0], tool=replace(tool, report_filename="TEST-first.xml")
    )
    calls = []

    def run(command: list[str], **_kwargs: object) -> int:
        """Implement the run helper."""
        calls.append(command[-1])
        if command[-1] == "first":
            Path("TEST-first.xml").write_text(
                f'<testsuites><testsuite {tag}s="1"><testcase name="example">'
                f'<{tag} message="fixture">details</{tag}>'
                "<system-out>existing output</system-out></testcase>"
                '<testcase name="pending"><skipped/></testcase>'
                "</testsuite></testsuites>",
                encoding="utf-8",
            )
            return code
        return 0

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["--check", "--jobs", "1", "--fail-fast"]) == 0
    assert calls == ["first", "second"]
    terminal = capsys.readouterr().out
    assert f"first WARNING (exit {code}" in terminal
    assert "1 passed, 1 warning" in terminal
    report = ET.parse("TEST-first.xml")
    assert report.getroot().attrib == {
        "tests": "2",
        "failures": "0",
        "errors": "0",
        "skipped": "1",
    }
    assert report.find(".//failure") is None
    assert report.find(".//error") is None
    assert (
        report.findtext(".//system-out")
        == "existing output\n\nWARNING: fixture\ndetails"
    )


def test_version_uses_wrapper_output_and_falls_back_to_package_metadata(
    monkeypatch: pytest.MonkeyPatch,
    tools: list[Capability],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Test version uses wrapper output and falls back to package metadata."""
    tools.append(capability("third"))
    tools.append(capability("fourth"))
    for index, installed in enumerate(tools[:3]):
        tool = installed.tool
        assert tool is not None
        tools[index] = replace(
            installed, tool=replace(tool, supports_version=True)
        )
    calls = []

    def run(
        command: list[str], *, timeout: float, **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Respond to the controller version probe."""
        calls.append(command)
        if command[-2] == "second":
            raise subprocess.TimeoutExpired(command, timeout)
        if command[-2] == "third":
            return subprocess.CompletedProcess(command, 0, "third 1.0\n", "")
        version = {"name": "first", "version": "1.0", "backends": {"backend": "2.0"}}
        return subprocess.CompletedProcess(command, 0, json.dumps(version), "")

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.run", run)
    with pytest.raises(SystemExit) as stopped:
        main(["--version"])
    assert stopped.value.code == 0
    captured = capsys.readouterr()
    assert captured.err == "devdull-python: second: version query timed out\n"
    assert json.loads(captured.out) == {
        "name": "devdull-python",
        "version": __version__,
        "tools": [
            {
                "name": "first",
                "version": "1.0",
                "backends": {"backend": "2.0"},
            },
            {
                "name": "second",
                "version": "1.0",
                "backends": {},
            },
            {
                "name": "third",
                "version": "1.0",
                "backends": {},
            },
            {
                "name": "fourth",
                "version": "1.0",
                "backends": {},
            },
        ],
    }
    assert calls == [
        [sys.executable, "-m", WORKER_MODULE, f"sample.{name}:main", name, "--version"]
        for name in ("first", "second", "third")
    ]


@pytest.mark.parametrize("verbose", [False, True])
def test_list_reports_readiness_and_optional_details_without_running(
    monkeypatch: pytest.MonkeyPatch,
    tools: list[Capability],
    capsys: pytest.CaptureFixture[str],
    verbose: bool,
) -> None:
    """Test list reports readiness and optional details without running."""
    tools.append(capability("unavailable", "missing dependency"))

    def forbidden(*args: object, **kwargs: object) -> Never:
        """Implement the forbidden helper."""
        raise AssertionError("list must not run a process")

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.Popen", forbidden)
    assert main(["--list", *(["--verbose"] if verbose else [])]) == 0
    output = capsys.readouterr().out
    rows = [line.split(maxsplit=3) for line in output.splitlines()]
    assert ["first", "1.0", "READY", "Sample checks"] in rows
    assert ["unavailable", "1.0", "UNAVAILABLE", "Sample checks"] in rows
    assert "3 tools: 2 ready, 1 unavailable" in output
    assert "missing dependency" in output
    assert ("package: sample-first" in output) == verbose
    assert ("location: /environment" in output) == verbose
    assert (f"Python: {sys.executable}" in output) == verbose


@pytest.mark.usefixtures("tools")
@pytest.mark.parametrize("arguments", [[], ["second", "first"]])
def test_run_uses_defaults_current_interpreter_directory_and_order(
    monkeypatch: pytest.MonkeyPatch, arguments: list[str]
) -> None:
    """Test run uses defaults current interpreter directory and order."""
    calls = []

    def run(command: list[str], **kwargs: object) -> int:
        """Implement the run helper."""
        calls.append((command, kwargs))
        return 0

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["--check", "--jobs", "1", *arguments]) == 0
    names = arguments or ["first", "second"]
    assert [call[0] for call in calls] == [
        [sys.executable, "-m", WORKER_MODULE, f"sample.{name}:main", name]
        for name in names
    ]
    assert all(kwargs["cwd"] == Path.cwd() for _, kwargs in calls)
    assert all("stdout" in kwargs and "stderr" in kwargs for _, kwargs in calls)


def test_controller_passes_shared_line_length_to_capable_tools(
    monkeypatch: pytest.MonkeyPatch, tools: list[Capability]
) -> None:
    """Test controller passes shared line length to capable tools."""
    tool = tools[0].tool
    assert tool is not None
    tools[0] = replace(
        tools[0],
        tool=replace(tool, supports_line_length=True),
    )
    calls = []

    def run(command: list[str], **_kwargs: object) -> int:
        """Record the invocation and report success."""
        calls.append(command)
        return 0

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.Popen", fake_popen(run))

    assert main(["--check", "--jobs", "1", "first"]) == 0
    assert calls[0][-1] == "--line-length=88"


def test_run_resolves_platform_once_for_tools_that_accept_it(
    monkeypatch: pytest.MonkeyPatch, tools: list[Capability]
) -> None:
    """Test run resolves platform once for tools that accept it."""
    tools[0] = capability("first", accepts_platform_scope=True)
    tools.append(capability("third", accepts_platform_scope=True))
    scope = PlatformScan(Platform.GITHUB, frozenset({".github", ".custom"}))
    payload = scope.worker_environment()
    for key in payload:
        monkeypatch.delenv(key, raising=False)
    resolutions = []
    environments = {}

    def resolve(platform: Platform | None) -> PlatformScan:
        """Implement the resolve helper."""
        resolutions.append(platform)
        return scope

    def run(command: list[str], *, env: dict[str, str], **_kwargs: object) -> int:
        """Implement the run helper."""
        environments[command[4]] = {key: env[key] for key in payload if key in env}
        return 0

    monkeypatch.setattr("devdull.orchestrator.cli.resolve_platform_scan", resolve)
    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["--check", "--jobs", "1", "--platform", "GitHub"]) == 0
    assert resolutions == [Platform.GITHUB]
    assert environments == {"first": payload, "second": {}, "third": payload}


@pytest.mark.usefixtures("tools")
@pytest.mark.parametrize(
    "codes,expected",
    [([1, 0], 1), ([7, 0], 2), ([-9, 0], 2), ([2, 1], 1), ([1, 2], 1)],
)
def test_failures_continue_and_findings_status_takes_precedence(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    codes: list[int],
    expected: int,
) -> None:
    """Test failures continue and findings status takes precedence."""
    returned = iter(codes)
    monkeypatch.setattr(
        "devdull.orchestrator.cli.subprocess.Popen",
        fake_popen(lambda *args, **kwargs: next(returned)),
    )
    assert main(["--check", "--jobs", "1"]) == expected
    output = capsys.readouterr().out
    assert f"exit {codes[0]}" in output
    assert f"exit {codes[1]}" in output
    assert "second" in output


@pytest.mark.usefixtures("tools")
def test_fail_fast_reports_unattempted_tools(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test fail fast reports unattempted tools."""
    calls = []

    def run(command: list[str], **_kwargs: object) -> int:
        """Implement the run helper."""
        calls.append(command)
        return 2

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["--check", "--jobs", "1", "--fail-fast"]) == 2
    assert len(calls) == 1
    assert (
        "second SKIPPED (--fail-fast) [100%] | Files covered: N/A"
        in capsys.readouterr().out
    )


@pytest.mark.usefixtures("tools")
def test_fail_fast_continues_after_findings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test fail fast continues after findings."""
    calls = []

    def run(command: list[str], **_kwargs: object) -> int:
        """Implement the run helper."""
        calls.append(command[-1])
        return 1 if len(calls) == 1 else 0

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["--check", "--jobs", "1", "--fail-fast"]) == 1
    assert calls == ["first", "second"]


@pytest.mark.usefixtures("tools")
def test_default_runs_tools_concurrently(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test default runs tools concurrently."""
    barrier = threading.Barrier(2)

    def run(_command: list[str], **_kwargs: object) -> int:
        """Implement the run helper."""
        barrier.wait(timeout=5)
        return 0

    monkeypatch.setattr("devdull.orchestrator.cli.os.cpu_count", lambda: 2)
    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["--check"]) == 0


def test_duplicate_unavailable_registrations_are_both_reported(
    tools: list[Capability], capsys: pytest.CaptureFixture[str]
) -> None:
    """Test duplicate unavailable registrations are both reported."""
    tools[:] = [capability("first", "duplicate"), capability("first", "duplicate")]
    assert main(["--check"]) == 2
    output = capsys.readouterr().out
    assert output.count("first UNAVAILABLE (exit 2") == 2
    assert "SKIPPED" not in output


@pytest.mark.usefixtures("tools")
@pytest.mark.parametrize("jobs", ["0", "-1", "invalid"])
def test_invalid_job_count_is_rejected(jobs: str) -> None:
    """Test invalid job count is rejected."""
    with pytest.raises(SystemExit) as exc:
        main(["--check", "--jobs", jobs])
    assert exc.value.code == 2


@pytest.mark.usefixtures("tools")
@pytest.mark.parametrize("arguments", [["unknown"], ["first", "first"]])
def test_invalid_selection_runs_nothing(
    monkeypatch: pytest.MonkeyPatch, arguments: list[str]
) -> None:
    """Test invalid selection runs nothing."""

    def forbidden(*args: object, **kwargs: object) -> Never:
        """Implement the forbidden helper."""
        raise AssertionError("invalid selection must run nothing")

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.run", forbidden)
    assert main(["--check", *arguments]) == 2


def test_empty_environment_is_visible_and_cannot_pass_a_run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test empty environment is visible and cannot pass a run."""
    monkeypatch.setattr("devdull.orchestrator.cli.discover", list)
    assert main(["--list"]) == 0
    assert "No registered tools" in capsys.readouterr().out
    assert main(["--check", "--jobs", "1"]) == 2


def test_unavailable_tool_does_not_prevent_ready_tool_execution(
    monkeypatch: pytest.MonkeyPatch,
    tools: list[Capability],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Test unavailable tool does not prevent ready tool execution."""
    tools[0] = capability("first", "missing dependency")
    calls = []

    def run(command: list[str], **_kwargs: object) -> int:
        """Implement the run helper."""
        calls.append(command[-1])
        return 0

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["--check", "--jobs", "1"]) == 2
    assert calls == ["second"]
    assert "UNAVAILABLE" in capsys.readouterr().out


@pytest.mark.usefixtures("tools")
def test_launch_error_is_reported_and_later_tools_run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test launch error is reported and later tools run."""
    calls = []

    def run(command: list[str], **_kwargs: object) -> int:
        """Implement the run helper."""
        calls.append(command[-1])
        if len(calls) == 1:
            raise PermissionError("denied")
        return 0

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["--check", "--jobs", "1"]) == 2
    assert calls == ["first", "second"]
    errors = capsys.readouterr().err
    assert "ERRORS [first]" in errors
    assert "denied" in errors


@pytest.mark.usefixtures("tools")
def test_markdown_summary_includes_unstarted_tools_after_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Test markdown summary includes unstarted tools after error."""
    monkeypatch.setattr(
        "devdull.orchestrator.cli.subprocess.Popen",
        fake_popen(lambda *args, **kwargs: 2),
    )
    report = tmp_path / "summary.md"
    report.write_text("old report\n")
    assert (
        main(
            ["--check", "--jobs", "1", "--fail-fast", "--summary-markdown", str(report)]
        )
        == 2
    )
    content = report.read_text(encoding="utf-8")
    assert "Overall exit code: 2" in content
    assert "| first | ERROR | 2 |" in content
    assert "| second | NOT RUN | - | - |" in content
    assert "old report" not in content


@pytest.mark.usefixtures("tools")
@pytest.mark.parametrize("tool_status,expected", [(0, 2), (1, 1)])
def test_markdown_failure_preserves_findings_status(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    tool_status: int,
    expected: int,
) -> None:
    """Test markdown failure preserves findings status."""
    monkeypatch.setattr(
        "devdull.orchestrator.cli.subprocess.Popen",
        fake_popen(lambda *args, **kwargs: tool_status),
    )
    destination = tmp_path / "directory.md"
    destination.mkdir()
    assert main(["--check", "--summary-markdown", str(destination)]) == expected
    assert "cannot write Markdown summary" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == [destination]


@pytest.mark.usefixtures("tools")
def test_invalid_markdown_destination_does_not_run_tools(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test invalid markdown destination does not run tools."""

    def forbidden(*args: object, **kwargs: object) -> Never:
        """Implement the forbidden helper."""
        raise AssertionError("invalid summary path must not run tools")

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.Popen", forbidden)
    assert main(["--check", "--summary-markdown", str(tmp_path / "summary.txt")]) == 2
    assert "must end in .md" in capsys.readouterr().err


def test_worker_invokes_default_arguments_and_resets_program_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test worker invokes default arguments and resets program name."""
    received = []

    def entry(arguments: list[str]) -> int:
        """Implement the entry helper."""
        received.append((arguments, sys.argv[:]))
        return 1

    monkeypatch.setattr("devdull.orchestrator.worker.EntryPoint.load", lambda _: entry)
    monkeypatch.setattr(sys, "argv", ["worker", "sample:main", "example"])
    assert worker_main() == 1
    assert received == [([], ["example"])]


@pytest.mark.parametrize("entry", [object(), lambda _: None])
def test_worker_rejects_invalid_callables_and_exit_codes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], entry: object
) -> None:
    """Test worker rejects invalid callables and exit codes."""
    monkeypatch.setattr("devdull.orchestrator.worker.EntryPoint.load", lambda _: entry)
    monkeypatch.setattr(sys, "argv", ["worker", "sample:main", "example"])
    assert worker_main() == 2
    assert "TypeError" in capsys.readouterr().err


def test_worker_classifies_plugin_crashes_as_tool_errors(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test worker classifies plugin crashes as tool errors."""

    def crash(arguments: list[str]) -> Never:
        """Implement the crash helper."""
        raise RuntimeError("plugin crashed")

    monkeypatch.setattr("devdull.orchestrator.worker.EntryPoint.load", lambda _: crash)
    monkeypatch.setattr(sys, "argv", ["worker", "sample:main", "example"])
    assert worker_main() == 2
    assert "RuntimeError: plugin crashed" in capsys.readouterr().err


@pytest.mark.parametrize("empty", [False, True])
def test_json_listing_is_parseable_and_preserves_unavailable_tools(
    tools: list[Capability], capsys: pytest.CaptureFixture[str], empty: bool
) -> None:
    """Test json listing is parseable and preserves unavailable tools."""
    if empty:
        tools.clear()
    else:
        tools.append(capability("missing", "dependency missing"))
        tools.append(
            Capability(
                "broken", "sample-broken", "1.0", "/environment", None, "import failed"
            )
        )
    assert main(["--list", "--json"]) == 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert not captured.err
    assert payload["python"] == sys.executable
    assert (
        payload["summary"] == {"total": 0, "ready": 0, "unavailable": 0}
        if empty
        else payload["summary"] == {"total": 4, "ready": 2, "unavailable": 2}
    )
    assert [tool["name"] for tool in payload["tools"]] == [item.name for item in tools]
    if not empty:
        assert payload["tools"][0]["status"] == "READY"
        assert payload["tools"][0]["location"] == "/environment"
        assert payload["tools"][-1]["status"] == "UNAVAILABLE"
        assert payload["tools"][-1]["description"] is None
        assert payload["tools"][-1]["problem"] == "import failed"


def test_worker_forwards_report_arguments(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test worker forwards report arguments."""
    arguments = ["-o", "/reports/result.xml"]
    received = []

    def entry(options: list[str]) -> int:
        """Implement the entry helper."""
        received.append((options, sys.argv[:]))
        return 0

    monkeypatch.setattr("devdull.orchestrator.worker.EntryPoint.load", lambda _: entry)
    monkeypatch.setattr(sys, "argv", ["worker", "sample:main", "example", *arguments])
    assert worker_main() == 0
    assert received == [(arguments, ["example", *arguments])]


@pytest.mark.parametrize(
    "filenames",
    [(None, "second.xml"), ("../outside.xml", "second.xml"), ("same.xml", "SAME.xml")],
)
def test_invalid_report_registration_prevents_all_execution(
    monkeypatch: pytest.MonkeyPatch,
    tools: list[Capability],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    filenames: tuple[str | None, str],
) -> None:
    """Test invalid report registration prevents all execution."""
    for index, filename in enumerate(filenames):
        tool = tools[index].tool
        assert tool is not None
        tools[index] = replace(
            tools[index], tool=replace(tool, report_filename=filename)
        )

    def forbidden(*args: object, **kwargs: object) -> Never:
        """Implement the forbidden helper."""
        raise AssertionError("invalid reports must not launch a scan")

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.Popen", forbidden)
    directory = tmp_path / "reports"
    assert main(["--check", "--output-dir", str(directory)]) == 2
    assert not directory.exists()
    assert "devdull-python:" in capsys.readouterr().err
