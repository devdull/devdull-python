"""Test scheduling and statuses without child processes."""

import io
import sys
import threading
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from dev.dull.common import Tool
from dev.dull.orchestrator.cli import WORKER_MODULE, main
from dev.dull.orchestrator.discovery import Capability
from dev.dull.orchestrator.worker import main as worker_main

pytestmark = pytest.mark.unit


def capability(name, problem=""):
    return Capability(
        name,
        f"sample-{name}",
        "1.0",
        "/environment",
        Tool(name, "Sample checks", f"sample.{name}:main"),
        problem,
    )


def fake_popen(run):
    class Process:
        def __init__(self, code):
            self.returncode = code
            self.stdout = io.StringIO()

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            self.stdout.close()

        def wait(self):
            return self.returncode

    def launch(command, **kwargs):
        return Process(run(command, **kwargs).returncode)

    return launch


@pytest.fixture
def tools(monkeypatch):
    installed = [capability("first"), capability("second")]
    monkeypatch.setattr("dev.dull.orchestrator.cli.discover", lambda: installed)
    return installed


@pytest.mark.parametrize("verbose", [False, True])
def test_list_reports_readiness_and_optional_details_without_running(
    monkeypatch, tools, capsys, verbose
):
    tools.append(capability("unavailable", "missing dependency"))

    def forbidden(*args, **kwargs):
        raise AssertionError("list must not run a process")

    monkeypatch.setattr("dev.dull.orchestrator.cli.subprocess.Popen", forbidden)
    assert main(["list", *(["--verbose"] if verbose else [])]) == 0
    output = capsys.readouterr().out
    rows = [line.split(maxsplit=3) for line in output.splitlines()]
    assert ["first", "1.0", "READY", "Sample checks"] in rows
    assert ["unavailable", "1.0", "UNAVAILABLE", "Sample checks"] in rows
    assert "3 tools: 2 ready, 1 unavailable" in output
    assert "missing dependency" in output
    assert ("package: sample-first" in output) == verbose
    assert ("location: /environment" in output) == verbose
    assert (f"Python: {sys.executable}" in output) == verbose


@pytest.mark.parametrize("arguments", [[], ["second", "first"]])
def test_run_uses_defaults_current_interpreter_directory_and_order(
    monkeypatch, tools, arguments
):
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("dev.dull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["run", "--jobs", "1", *arguments]) == 0
    names = arguments or ["first", "second"]
    assert [call[0] for call in calls] == [
        [sys.executable, "-m", WORKER_MODULE, f"sample.{name}:main", name]
        for name in names
    ]
    assert all(kwargs["cwd"] == Path.cwd() for _, kwargs in calls)
    assert all("stdout" in kwargs and "stderr" in kwargs for _, kwargs in calls)


@pytest.mark.parametrize(
    "codes,expected", [([1, 0], 1), ([7, 0], 2), ([-9, 0], 2), ([2, 1], 2)]
)
def test_failures_continue_and_error_status_takes_precedence(
    monkeypatch, tools, capsys, codes, expected
):
    returned = iter(codes)
    monkeypatch.setattr(
        "dev.dull.orchestrator.cli.subprocess.Popen",
        fake_popen(lambda *args, **kwargs: SimpleNamespace(returncode=next(returned))),
    )
    assert main(["run", "--jobs", "1"]) == expected
    output = capsys.readouterr().out
    assert f"exit {codes[0]}" in output
    assert f"exit {codes[1]}" in output
    assert "second" in output


def test_fail_fast_reports_unattempted_tools(monkeypatch, tools, capsys):
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=2)

    monkeypatch.setattr("dev.dull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["run", "--jobs", "1", "--fail-fast"]) == 2
    assert len(calls) == 1
    assert "1 tools not run (--fail-fast)" in capsys.readouterr().out


def test_fail_fast_continues_after_findings(monkeypatch, tools):
    calls = []

    def run(command, **kwargs):
        calls.append(command[-1])
        return SimpleNamespace(returncode=1 if len(calls) == 1 else 0)

    monkeypatch.setattr("dev.dull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["run", "--jobs", "1", "--fail-fast"]) == 1
    assert calls == ["first", "second"]


def test_default_runs_tools_concurrently(monkeypatch, tools):
    barrier = threading.Barrier(2)

    def run(command, **kwargs):
        barrier.wait(timeout=5)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("dev.dull.orchestrator.cli.os.cpu_count", lambda: 2)
    monkeypatch.setattr("dev.dull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["run"]) == 0


def test_duplicate_unavailable_registrations_are_both_reported(
    monkeypatch, tools, capsys
):
    tools[:] = [capability("first", "duplicate"), capability("first", "duplicate")]
    assert main(["run"]) == 2
    output = capsys.readouterr().out
    assert output.count("first UNAVAILABLE (exit 2") == 2
    assert "tools not run" not in output


@pytest.mark.parametrize("jobs", ["0", "-1", "invalid"])
def test_invalid_job_count_is_rejected(monkeypatch, tools, jobs):
    with pytest.raises(SystemExit) as exc:
        main(["run", "--jobs", jobs])
    assert exc.value.code == 2


@pytest.mark.parametrize("arguments", [["unknown"], ["first", "first"]])
def test_invalid_selection_runs_nothing(monkeypatch, tools, arguments):
    def forbidden(*args, **kwargs):
        raise AssertionError("invalid selection must run nothing")

    monkeypatch.setattr("dev.dull.orchestrator.cli.subprocess.run", forbidden)
    assert main(["run", *arguments]) == 2


def test_empty_environment_is_visible_and_cannot_pass_a_run(monkeypatch, capsys):
    monkeypatch.setattr("dev.dull.orchestrator.cli.discover", lambda: [])
    assert main(["list"]) == 0
    assert "No registered tools" in capsys.readouterr().out
    assert main(["run", "--jobs", "1"]) == 2


def test_unavailable_tool_does_not_prevent_ready_tool_execution(
    monkeypatch, tools, capsys
):
    tools[0] = capability("first", "missing dependency")
    calls = []

    def run(command, **kwargs):
        calls.append(command[-1])
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("dev.dull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["run", "--jobs", "1"]) == 2
    assert calls == ["second"]
    assert "UNAVAILABLE" in capsys.readouterr().out


def test_launch_error_is_reported_and_later_tools_run(monkeypatch, tools, capsys):
    calls = []

    def run(command, **kwargs):
        calls.append(command[-1])
        if len(calls) == 1:
            raise PermissionError("denied")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("dev.dull.orchestrator.cli.subprocess.Popen", fake_popen(run))
    assert main(["run", "--jobs", "1"]) == 2
    assert calls == ["first", "second"]
    assert "denied" in capsys.readouterr().err


def test_markdown_summary_includes_unstarted_tools_after_error(
    monkeypatch, tools, tmp_path
):
    monkeypatch.setattr(
        "dev.dull.orchestrator.cli.subprocess.Popen",
        fake_popen(lambda *args, **kwargs: SimpleNamespace(returncode=2)),
    )
    report = tmp_path / "summary.md"
    report.write_text("old report\n")
    assert main(["run", "--jobs", "1", "--fail-fast", "--summary-markdown", str(report)]) == 2
    content = report.read_text(encoding="utf-8")
    assert "Overall exit code: 2" in content
    assert "| first | ERROR | 2 |" in content
    assert "| second | NOT RUN | - | - |" in content
    assert "old report" not in content


def test_markdown_failure_is_a_controller_error(monkeypatch, tools, tmp_path, capsys):
    monkeypatch.setattr(
        "dev.dull.orchestrator.cli.subprocess.Popen",
        fake_popen(lambda *args, **kwargs: SimpleNamespace(returncode=0)),
    )
    destination = tmp_path / "directory.md"
    destination.mkdir()
    assert main(["run", "--summary-markdown", str(destination)]) == 2
    assert "cannot write Markdown summary" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == [destination]


def test_invalid_markdown_destination_does_not_run_tools(
    monkeypatch, tools, tmp_path, capsys
):
    def forbidden(*args, **kwargs):
        raise AssertionError("invalid summary path must not run tools")

    monkeypatch.setattr("dev.dull.orchestrator.cli.subprocess.Popen", forbidden)
    assert main(["run", "--summary-markdown", str(tmp_path / "summary.txt")]) == 2
    assert "must end in .md" in capsys.readouterr().err


def test_worker_invokes_default_arguments_and_resets_program_name(monkeypatch):
    received = []

    def entry(arguments):
        received.append((arguments, sys.argv[:]))
        return 1

    monkeypatch.setattr("dev.dull.orchestrator.worker.EntryPoint.load", lambda _: entry)
    monkeypatch.setattr(sys, "argv", ["worker", "sample:main", "example"])
    assert worker_main() == 1
    assert received == [([], ["example"])]


@pytest.mark.parametrize("entry", [object(), lambda _: None])
def test_worker_rejects_invalid_callables_and_exit_codes(monkeypatch, capsys, entry):
    monkeypatch.setattr("dev.dull.orchestrator.worker.EntryPoint.load", lambda _: entry)
    monkeypatch.setattr(sys, "argv", ["worker", "sample:main", "example"])
    assert worker_main() == 2
    assert "TypeError" in capsys.readouterr().err


def test_worker_classifies_plugin_crashes_as_tool_errors(monkeypatch, capsys):
    def crash(arguments):
        raise RuntimeError("plugin crashed")

    monkeypatch.setattr("dev.dull.orchestrator.worker.EntryPoint.load", lambda _: crash)
    monkeypatch.setattr(sys, "argv", ["worker", "sample:main", "example"])
    assert worker_main() == 2
    assert "RuntimeError: plugin crashed" in capsys.readouterr().err


@pytest.mark.parametrize("empty", [False, True])
def test_json_listing_is_parseable_and_preserves_unavailable_tools(
    monkeypatch, tools, capsys, empty
):
    import json

    if empty:
        tools.clear()
    else:
        tools.append(capability("missing", "dependency missing"))
        tools.append(
            Capability(
                "broken", "sample-broken", "1.0", "/environment", None, "import failed"
            )
        )
    assert main(["list", "--json"]) == 0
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


def test_worker_forwards_report_arguments(monkeypatch):
    arguments = ["-o", "/reports/result.xml"]
    received = []

    def entry(options):
        received.append((options, sys.argv[:]))
        return 0

    monkeypatch.setattr("dev.dull.orchestrator.worker.EntryPoint.load", lambda _: entry)
    monkeypatch.setattr(sys, "argv", ["worker", "sample:main", "example", *arguments])
    assert worker_main() == 0
    assert received == [(arguments, ["example", *arguments])]


@pytest.mark.parametrize(
    "filenames",
    [(None, "second.xml"), ("../outside.xml", "second.xml"), ("same.xml", "SAME.xml")],
)
def test_invalid_report_registration_prevents_all_execution(
    monkeypatch, tools, tmp_path, capsys, filenames
):
    for index, filename in enumerate(filenames):
        tools[index] = replace(
            tools[index], tool=replace(tools[index].tool, report_filename=filename)
        )

    def forbidden(*args, **kwargs):
        raise AssertionError("invalid reports must not launch a scan")

    monkeypatch.setattr("dev.dull.orchestrator.cli.subprocess.Popen", forbidden)
    directory = tmp_path / "reports"
    assert main(["run", "--output-dir", str(directory)]) == 2
    assert not directory.exists()
    assert "dull:" in capsys.readouterr().err
