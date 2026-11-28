import json
import xml.etree.ElementTree as ET
import subprocess
from pathlib import Path

import pytest

from dullcheck.wuff.cli import main, _print_summary, _print_fixability_summary, _print_ruff_output
from dullcheck.wuff import __version__
from dullcheck.wuff.runner import Scan


pytestmark = pytest.mark.unit


@pytest.mark.parametrize("argument", ["--help", "--version"])
def test_informational_commands(tmp_path, monkeypatch, argument):
    monkeypatch.chdir(tmp_path)
    assert main([argument]) == 0
    assert not (tmp_path / "TEST-ruff.xml").exists()


@pytest.mark.parametrize("argument", ["-o", "--output"])
def test_missing_output_value_writes_error_report(tmp_path, monkeypatch, argument):
    monkeypatch.chdir(tmp_path)
    assert main([argument]) == 2
    assert ET.parse("TEST-ruff.xml").find(".//error") is not None


@pytest.mark.parametrize("argument", ["--verbose", "-v"])
def test_ruff_verbose_options_are_forwarded(tmp_path, monkeypatch, argument):
    monkeypatch.chdir(tmp_path)
    captured = []
    monkeypatch.setattr("dullcheck.wuff.cli.scan", lambda paths, options, result: captured.append((paths, options)))
    assert main([argument]) == 0
    assert captured == [([], [argument])]


def test_forwarded_arguments_preserve_paths_values_and_order(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    captured = []
    monkeypatch.setattr("dullcheck.wuff.cli.scan", lambda paths, options, result: captured.append((paths, options)))
    arguments = ["--future-option", "value", "src", "--config", "custom.toml", "tests", "--config", "lint.ignore=['F841']"]
    assert main([*arguments, "-o", "report.xml"]) == 0
    assert captured == [([], arguments)]


@pytest.mark.parametrize("output_args", [
    ["-o", "report.xml"], ["--output", "report.xml"],
    ["--output=report.xml"], ["-oreport.xml"],
])
def test_output_option_forms_preserve_ruff_arguments(tmp_path, monkeypatch, output_args):
    monkeypatch.chdir(tmp_path)
    captured = []
    monkeypatch.setattr("dullcheck.wuff.cli.scan", lambda paths, options, result: captured.append(options))
    assert main(["src", *output_args, "--ignore", "F841"]) == 0
    assert captured == [["src", "--ignore", "F841"]]
    assert (tmp_path / "report.xml").is_file()


@pytest.mark.parametrize("arguments", [
    ["--out", "ruff-value"], ["--output-format", "json"],
    ["--output-file=ruff.txt"], ["--ver"],
    ["--", "--output", "ruff.txt", "--version", "--help"],
])
def test_ruff_options_are_not_consumed_as_wuff_options(tmp_path, monkeypatch, arguments):
    monkeypatch.chdir(tmp_path)
    captured = []
    monkeypatch.setattr("dullcheck.wuff.cli.scan", lambda paths, options, result: captured.append(options))
    assert main(arguments) == 0
    assert captured == [arguments[1:] if arguments[0] == "--" else arguments]
    assert (tmp_path / "TEST-ruff.xml").is_file()


@pytest.mark.parametrize("stdout,returncode,expected", [
    ("ruff 0.15.1\n", 0, "ruff 0.15.1\n"),
    ("", 0, ""),
    ("", 2, ""),
])
def test_version_combines_available_versions(fp, tmp_path, monkeypatch, capsys, stdout, returncode, expected):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("dullcheck.wuff.runner.shutil.which", lambda _: "ruff")
    fp.register(["ruff", "--version"], stdout=stdout, stderr="", returncode=returncode)
    assert main(["--version"]) == 0
    assert capsys.readouterr().out == f"wuff {__version__}\n{expected}"
    assert list(fp.calls) == [["ruff", "--version"]]
    assert not (tmp_path / "TEST-ruff.xml").exists()


def test_version_succeeds_without_ruff(fp, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("dullcheck.wuff.runner.shutil.which", lambda _: None)
    assert main(["--version"]) == 0
    assert capsys.readouterr().out == f"wuff {__version__}\n"
    assert not fp.calls


def test_help_does_not_run_ruff(fp, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["--help"]) == 0
    assert not fp.calls


def test_missing_tool_writes_selected_report(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("dullcheck.wuff.runner.shutil.which", lambda _: None)
    assert main(["--output", "results/TEST-custom.xml"]) == 2
    assert ET.parse("results/TEST-custom.xml").find(".//error") is not None


def test_unwritable_report(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("dullcheck.wuff.cli.scan", lambda *args: None)
    (tmp_path / "blocked").write_text("existing file")
    assert main(["-o", "blocked/TEST-ruff.xml"]) == 2
    assert "cannot write report" in capsys.readouterr().err


def test_tooling_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    def fail(*args):
        raise OSError("boom")
    monkeypatch.setattr("dullcheck.wuff.cli.scan", fail)
    assert main([]) == 2
    assert ET.parse("TEST-ruff.xml").find(".//error").get("message") == "boom"


def test_process_failure_details_reach_stderr_and_junit(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    def fail(*args):
        raise subprocess.CalledProcessError(2, ["ruff", "check"], stderr="Invalid config: example.toml")
    monkeypatch.setattr("dullcheck.wuff.cli.scan", fail)
    assert main([]) == 2
    error = ET.parse("TEST-ruff.xml").find(".//error")
    assert "Invalid config: example.toml" in error.text
    assert "exit status 2" in error.text
    assert "Invalid config: example.toml" in capsys.readouterr().err


@pytest.mark.parametrize("stage", ["show files", "json", "full"])
def test_failed_ruff_command_has_completion_summary(fp, tmp_path, monkeypatch, capsys, stage):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("dullcheck.wuff.runner.shutil.which", lambda _: "ruff")
    bad, good = str(tmp_path / "bad.py"), str(tmp_path / "good.py")
    common = ["ruff", "check", "--no-fix", "--no-fix-only"]
    commands = {
        "show files": [*common, "--show-files"],
        "json": [*common, "--output-format", "json"],
        "full": [*common, "--output-format", "full"],
    }
    diagnostic = {
        "filename": bad, "code": "F821", "message": "Undefined name",
        "location": {"row": 1, "column": 1},
        "end_location": {"row": 1, "column": 8},
    }
    if stage != "show files":
        fp.register(commands["show files"], stdout=f"{bad}\n{good}\n")
    if stage == "full":
        fp.register(commands["json"], stdout=json.dumps([diagnostic]), returncode=1)
    fp.register(commands[stage], stderr="Ruff could not complete", returncode=2)
    fp.register(["ruff", "--version"], stdout="ruff 0.15.1\n")

    assert main([]) == 2
    captured = capsys.readouterr()
    assert "ERRORS" in captured.out
    assert "Ruff could not complete" in captured.out
    assert "1 error" in captured.out
    assert "PASSED" not in captured.out
    assert "generated JUnit XML file:" in captured.out
    assert "Ruff could not complete" in captured.err
    report = ET.parse("TEST-ruff.xml")
    assert report.getroot().get("errors") == "1"
    if stage != "show files":
        assert f"{good} SKIPPED" in captured.out
        assert report.find(".//skipped") is not None


def test_discovery_path_error_still_produces_report(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    def fail(*args):
        raise PermissionError("Cannot resolve discovered path")
    monkeypatch.setattr("dullcheck.wuff.cli.scan", fail)
    assert main([]) == 2
    assert "Cannot resolve discovered path" in ET.parse("TEST-ruff.xml").find(".//error").text


def test_programming_errors_are_not_hidden(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    def fail(*args):
        raise KeyError("bug")
    monkeypatch.setattr("dullcheck.wuff.cli.scan", fail)
    with pytest.raises(KeyError, match="bug"):
        main([])


@pytest.mark.parametrize("terminal,no_colour,colour_expected", [
    (True, False, True), (False, False, False), (True, True, False),
])
def test_file_status_colours_and_grouped_diagnostics(tmp_path, monkeypatch, capsys, terminal, no_colour, colour_expected):
    monkeypatch.setattr("sys.stdout.isatty", lambda: terminal)
    monkeypatch.delenv("NO_COLOR", raising=False)
    if no_colour:
        monkeypatch.setenv("NO_COLOR", "")
    bad, good = str(tmp_path / "bad.py"), str(tmp_path / "good.py")
    diagnostics = [
        {"filename": bad, "code": "F401", "message": "Unused import", "location": {"row": 1, "column": 8}},
        {"filename": bad, "code": "F821", "message": "Undefined name", "location": {"row": 2, "column": 1}},
    ]
    # Include duplicate discovery and a diagnostic-only path: each file must
    # appear once, with the same outcome as its JUnit testcase.
    _print_summary(Scan([good, good], diagnostics), Path("TEST-ruff.xml"))
    output = capsys.readouterr().out
    failure_status = "\033[31mFAILED\033[0m" if colour_expected else "FAILED"
    success_status = "\033[32mPASSED\033[0m" if colour_expected else "PASSED"
    lines = output.splitlines()
    assert lines[:2] == [
        f"{bad} {failure_status} [ 50%]",
        f"{good} {success_status} [100%]",
    ]
    assert " FAILURES " in output
    assert " short test summary info " in output
    assert output.index("FAILURES") < output.index("  F401: Unused import (1:8)")
    assert "  F821: Undefined name (2:1)" in lines
    short_summary = output.split(" short test summary info ", 1)[1]
    assert f"{failure_status} {bad}\n  F401: Unused import (1:8)\n  F821: Undefined name (2:1)" in short_summary
    assert "1 failed, 1 passed in 0.00s" in lines[-1]
    assert "2 files, 2 diagnostics" in lines[-1]
    assert f"generated JUnit XML file: {Path('TEST-ruff.xml').resolve()}" in lines[-2]


def test_empty_scan_summary_has_no_progress_or_failures(capsys):
    _print_summary(Scan(), Path("TEST-ruff.xml"))
    output = capsys.readouterr().out
    assert "no tests ran in 0.00s" in output
    assert "FAILURES" not in output
    assert "[100%]" not in output


@pytest.mark.parametrize("use_colour", [True, False])
def test_ruff_fix_information_is_green(capsys, use_colour):
    summary = "[*] 1 fixable with the `--fix` option."
    displayed_summary = "[*] 1 fixable with the `ruff check --fix` option."
    help_text = "help: Remove unused import: `os`"
    diagnostic = "F401 [*] `os` imported but unused"
    _print_ruff_output("\n".join([diagnostic, help_text, summary]), use_colour)
    _print_fixability_summary(summary, use_colour)
    output = capsys.readouterr().out
    if use_colour:
        assert f"\033[32m{help_text}\033[0m" in output
        assert f"\033[32m{displayed_summary}\033[0m" in output
        assert "\033[32mRuff fix guidance" in output
        assert output.endswith(f"{displayed_summary}\033[0m\n")
    else:
        assert "\033[" not in output
        assert output.endswith(displayed_summary + "\n")
    assert output.splitlines()[0] == diagnostic
