"""Tests for cli."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Never

import pytest
from devdull.wruff import __version__
from devdull.wruff.cli import (
    _print_fixability_summary,
    _print_ruff_output,
    _print_summary,
    main,
)
from devdull.wruff.runner import Scan, hidden_exclusion_option
from pytest_subprocess import FakeProcess

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("argument", ["-o", "--output"])
def test_missing_output_value_writes_error_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, argument: str
) -> None:
    """Test missing output value writes error report."""
    monkeypatch.chdir(tmp_path)
    assert main([argument]) == 2
    assert ET.parse("TEST-wruff.xml").find(".//error") is not None


@pytest.mark.parametrize("argument", ["--verbose", "-v"])
def test_ruff_verbose_options_are_forwarded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, argument: str
) -> None:
    """Test ruff verbose options are forwarded."""
    monkeypatch.chdir(tmp_path)
    captured = []
    monkeypatch.setattr(
        "devdull.wruff.cli.scan",
        lambda paths, options, *_: captured.append((paths, options)),
    )
    assert main([argument]) == 0
    assert captured == [([], ["--line-length=88", argument])]


def test_forwarded_arguments_preserve_paths_values_and_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test forwarded arguments preserve paths values and order."""
    monkeypatch.chdir(tmp_path)
    captured = []
    monkeypatch.setattr(
        "devdull.wruff.cli.scan",
        lambda paths, options, *_: captured.append((paths, options)),
    )
    arguments = [
        "--future-option",
        "value",
        "src",
        "--config",
        "custom.toml",
        "tests",
        "--config",
        "lint.ignore=['F841']",
    ]
    assert main([*arguments, "-o", "report.xml"]) == 0
    assert captured == [([], arguments)]


@pytest.mark.parametrize(
    "output_args",
    [
        ["-o", "report.xml"],
        ["--output", "report.xml"],
        ["--output=report.xml"],
        ["-oreport.xml"],
    ],
)
def test_output_option_forms_preserve_ruff_arguments(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output_args: list[str]
) -> None:
    """Test output option forms preserve ruff arguments."""
    monkeypatch.chdir(tmp_path)
    captured = []
    monkeypatch.setattr(
        "devdull.wruff.cli.scan", lambda paths, options, *_: captured.append(options)
    )
    assert main(["src", *output_args, "--ignore", "F841"]) == 0
    assert captured == [["--line-length=88", "src", "--ignore", "F841"]]
    assert (tmp_path / "report.xml").is_file()


def test_pyproject_line_length_overrides_shared_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test pyproject line length overrides shared fallback."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "pyproject.toml").write_text(
        "[tool.ruff]\nline-length = 120\n", encoding="utf-8"
    )
    captured = []
    monkeypatch.setattr(
        "devdull.wruff.cli.scan",
        lambda _paths, options, *_: captured.append(options),
    )

    assert main([]) == 0
    assert captured == [[]]


@pytest.mark.parametrize(
    "arguments",
    [
        ["--out", "ruff-value"],
        ["--output-format", "json"],
        ["--output-file=ruff.txt"],
        ["--ver"],
        ["--", "--output", "ruff.txt", "--version", "--help"],
    ],
)
def test_ruff_options_are_not_consumed_as_wruff_options(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, arguments: list[str]
) -> None:
    """Test ruff options are not consumed as wruff options."""
    monkeypatch.chdir(tmp_path)
    captured = []
    monkeypatch.setattr(
        "devdull.wruff.cli.scan", lambda paths, options, *_: captured.append(options)
    )
    assert main(arguments) == 0
    forwarded = arguments[1:] if arguments[0] == "--" else arguments
    assert captured == [["--line-length=88", *forwarded]]
    assert (tmp_path / "TEST-wruff.xml").is_file()


@pytest.mark.parametrize(
    "stdout,returncode,expected",
    [
        ("ruff 0.15.1\n", 0, "0.15.1"),
        ("", 0, None),
        ("", 2, None),
    ],
)
def test_version_combines_available_versions(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    fp: FakeProcess,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    stdout: str,
    returncode: int,
    expected: str | None,
) -> None:
    """Test version combines available versions."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("devdull.wruff.runner.shutil.which", lambda _: "ruff")
    fp.register(["ruff", "--version"], stdout=stdout, stderr="", returncode=returncode)
    assert main(["--version"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "name": "wruff",
        "version": __version__,
        "backends": {"ruff": expected},
    }
    assert list(fp.calls) == [["ruff", "--version"]]
    assert not (tmp_path / "TEST-wruff.xml").exists()


def test_version_succeeds_without_ruff(
    fp: FakeProcess,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Test version succeeds without ruff."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("devdull.wruff.runner.shutil.which", lambda _: None)
    assert main(["--version"]) == 0
    assert json.loads(capsys.readouterr().out)["backends"] == {"ruff": None}
    assert not fp.calls
    assert not (tmp_path / "TEST-wruff.xml").exists()


def test_help_does_not_run_ruff_or_write_report(
    fp: FakeProcess,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Test help does not run ruff or write report."""
    monkeypatch.chdir(tmp_path)
    assert main(["--help"]) == 0
    assert not fp.calls
    assert "Destination JUnit report." in capsys.readouterr().out
    assert not (tmp_path / "TEST-wruff.xml").exists()


def test_missing_tool_writes_selected_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test missing tool writes selected report."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("devdull.wruff.runner.shutil.which", lambda _: None)
    assert main(["--output", "results/TEST-custom.xml"]) == 2
    assert ET.parse("results/TEST-custom.xml").find(".//error") is not None


def test_unwritable_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test unwritable report."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("devdull.wruff.cli.scan", lambda *args: None)
    (tmp_path / "blocked").write_text("existing file")
    assert main(["-o", "blocked/TEST-wruff.xml"]) == 2
    assert "cannot write report" in capsys.readouterr().err


def test_tooling_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Test tooling error."""
    monkeypatch.chdir(tmp_path)

    def fail(*args: object) -> Never:
        """Implement the fail helper."""
        raise OSError("boom")

    monkeypatch.setattr("devdull.wruff.cli.scan", fail)
    assert main([]) == 2
    error = ET.parse("TEST-wruff.xml").find(".//error")
    assert error is not None
    assert error.attrib["message"] == "boom"


@pytest.mark.parametrize("stage", ["show files", "json", "full"])
def test_failed_ruff_command_has_completion_summary(
    fp: FakeProcess,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    stage: str,
) -> None:
    """Test failed ruff command has completion summary."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("devdull.wruff.runner.shutil.which", lambda _: "ruff")
    bad, good = str(tmp_path / "bad.py"), str(tmp_path / "good.py")
    common = [
        "ruff",
        "check",
        "--line-length=88",
        hidden_exclusion_option({".github"}),
        "--no-fix",
        "--no-fix-only",
    ]
    commands = {
        "show files": [*common, "--show-files"],
        "json": [*common, "--output-format", "json"],
        "full": [*common, "--output-format", "full"],
    }
    diagnostic = {
        "filename": bad,
        "code": "F821",
        "message": "Undefined name",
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
    report = ET.parse("TEST-wruff.xml")
    assert report.getroot().get("errors") == "1"
    assert "Ruff could not complete" in report.findtext(".//error", "")
    assert "exit status 2" in report.findtext(".//error", "")
    if stage != "show files":
        assert f"{good} SKIPPED" in captured.out
        assert report.find(".//skipped") is not None


def test_programming_errors_are_not_hidden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test programming errors are not hidden."""
    monkeypatch.chdir(tmp_path)

    def fail(*args: object) -> Never:
        """Implement the fail helper."""
        raise KeyError("bug")

    monkeypatch.setattr("devdull.wruff.cli.scan", fail)
    with pytest.raises(KeyError, match="bug"):
        main([])


@pytest.mark.parametrize(
    "terminal,no_colour,colour_expected",
    [
        (True, False, True),
        (False, False, False),
        (True, True, False),
    ],
)
def test_file_status_colours_and_grouped_diagnostics(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    terminal: bool,
    no_colour: bool,
    colour_expected: bool,
) -> None:
    """Test file status colours and grouped diagnostics."""
    monkeypatch.setattr("sys.stdout.isatty", lambda: terminal)
    monkeypatch.delenv("NO_COLOR", raising=False)
    if no_colour:
        monkeypatch.setenv("NO_COLOR", "")
    bad, good = str(tmp_path / "bad.py"), str(tmp_path / "good.py")
    diagnostics = [
        {
            "filename": bad,
            "code": "F401",
            "message": "Unused import",
            "location": {"row": 1, "column": 8},
        },
        {
            "filename": bad,
            "code": "F821",
            "message": "Undefined name",
            "location": {"row": 2, "column": 1},
        },
    ]
    # Include duplicate discovery and a diagnostic-only path: each file must
    # appear once, with the same outcome as its JUnit testcase.
    _print_summary(Scan([good, good], diagnostics), Path("TEST-wruff.xml"))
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
    assert (
        f"{failure_status} {bad}\n"
        "  F401: Unused import (1:8)\n  F821: Undefined name (2:1)" in short_summary
    )
    assert "1 failed, 1 passed in 0.00s" in lines[-1]
    assert "2 files, 2 diagnostics" in lines[-1]
    assert f"generated JUnit XML file: {Path('TEST-wruff.xml').resolve()}" in lines[-2]


def test_empty_scan_summary_has_no_progress_or_failures(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Test empty scan summary has no progress or failures."""
    _print_summary(Scan(), Path("TEST-wruff.xml"))
    output = capsys.readouterr().out
    assert "no tests ran in 0.00s" in output
    assert "FAILURES" not in output
    assert "[100%]" not in output


@pytest.mark.parametrize("use_colour", [True, False])
def test_ruff_fix_information_is_green(
    capsys: pytest.CaptureFixture[str], use_colour: bool
) -> None:
    """Test ruff fix information is green."""
    summary = "[*] 1 fixable with the `--fix` option."
    displayed_summary = "[*] 1 fixable with the `ruff check --fix` option."
    help_text = "help: Remove unused import: `os`"
    diagnostic = "F401 [*] `os` imported but unused"
    _print_ruff_output(f"{diagnostic}\n{help_text}\n{summary}", use_colour)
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
