import json
import subprocess
from types import SimpleNamespace

import pytest

from dev.dull.wruff.runner import Scan, hidden_exclusion_option, ruff_version, scan, validate_options


pytestmark = pytest.mark.unit


@pytest.fixture
def ruff_commands(monkeypatch):
    monkeypatch.setattr("dev.dull.wruff.runner.shutil.which", lambda _: "ruff")
    return (
        ["ruff", "check", hidden_exclusion_option({".github"}), "--no-fix", "--no-fix-only", "--show-files", "--", "."],
        ["ruff", "check", hidden_exclusion_option({".github"}), "--no-fix", "--no-fix-only", "--output-format", "json", "--", "."],
    )


@pytest.mark.parametrize("options", [
    ["--fix"], ["--add-noqa"], ["--diff"], ["--watch"], ["--output-file=x"],
    ["--output-format=json"], ["--exit-zero"], ["@args.txt"], ["--show-files"],
    ["--fix-only"], ["--add-noqa=reason"], ["--statistics"], ["--"],
    ["-w"], ["-qw"], ["-oreport.json"], ["-o", "report.json"], ["-e"], ["-h"],
])
def test_rejects_incompatible_options(options):
    with pytest.raises(ValueError):
        validate_options(options)


def test_preserves_caller_options():
    validate_options(["--config", "lint.select=['F']", "--exclude=vendor", "--no-preview"])


@pytest.mark.parametrize("options", [
    ["--future-lint-option", "value"], ["--future-flag"],
    ["--config"], ["--select="], ["--isolated=true"], ["-nq"],
])
def test_leaves_lint_option_validation_to_ruff(options):
    validate_options(options)


def test_new_lint_options_are_forwarded_unchanged(fp, ruff_commands):
    options = ["--future-lint-option", "value", "--future-flag"]
    discovery, check = ([*command[:2], *options, *command[2:]] for command in ruff_commands)
    fp.register(discovery, stdout="")
    fp.register(check, stdout="[]")
    scan(["."], options, Scan(), {".github"})
    assert list(fp.calls) == [discovery, check]


def test_forwarded_arguments_do_not_add_an_empty_path_separator(fp, monkeypatch):
    monkeypatch.setattr("dev.dull.wruff.runner.shutil.which", lambda _: "ruff")
    common = ["ruff", "check", "src", "--ignore", "F841", hidden_exclusion_option({".github"}), "--no-fix", "--no-fix-only"]
    discovery = [*common, "--show-files"]
    check = [*common, "--output-format", "json"]
    fp.register(discovery, stdout="")
    fp.register(check, stdout="[]")
    result = Scan()
    scan([], ["src", "--ignore", "F841"], result, {".github"})
    assert [run.arguments for run in result.commands] == [discovery, check]
    assert all("--" not in run.arguments for run in result.commands)


def test_commands_record_their_own_elapsed_time(fp, ruff_commands, monkeypatch):
    ticks = iter([10.0, 10.14, 20.0, 20.26])
    monkeypatch.setattr("dev.dull.wruff.runner.time", SimpleNamespace(perf_counter=lambda: next(ticks)))
    discovery, check = ruff_commands
    fp.register(discovery, stdout="")
    fp.register(check, stdout="[]")
    result = Scan()
    scan(["."], [], result, {".github"})
    assert [run.name for run in result.commands] == ["show files", "json"]
    assert [run.elapsed for run in result.commands] == pytest.approx([0.14, 0.26])


def test_missing_ruff(monkeypatch):
    monkeypatch.setattr("dev.dull.wruff.runner.shutil.which", lambda _: None)
    with pytest.raises(FileNotFoundError, match="PATH"):
        scan(["."], [], Scan(), {".github"})


@pytest.mark.parametrize("paths", [["-"], ["@args.txt"], ["--fix"]])
def test_rejects_non_filesystem_inputs(paths):
    with pytest.raises(ValueError, match="filesystem"):
        scan(paths, [], Scan(), {".github"})


@pytest.mark.parametrize("stdout,code", [
    ("oops", 0), ("{}", 0), ('[{}]', 1), ("[]", 1),
    (json.dumps([{"filename": "x.py", "message": "bad"}]), 1),
])
def test_invalid_diagnostics_do_not_lose_discovery(fp, ruff_commands, tmp_path, stdout, code):
    discovery, check = ruff_commands
    fp.register(discovery, stdout=str(tmp_path / "x.py") + "\n")
    fp.register(check, stdout=stdout, returncode=code)
    result = Scan()
    with pytest.raises(ValueError):
        scan(["."], [], result, {".github"})
    assert result.files == [str(tmp_path / "x.py")]
    assert list(fp.calls) == [discovery, check]
    assert [run.arguments for run in result.commands] == [discovery, check]


def test_execution_error(fp, ruff_commands):
    def fail(process):
        raise OSError("permission denied")
    discovery, _ = ruff_commands
    fp.register(discovery, callback=fail)
    with pytest.raises(OSError, match="permission denied"):
        scan(["."], [], Scan(), {".github"})
    assert list(fp.calls) == [discovery]


@pytest.mark.parametrize("error", [PermissionError("denied"), subprocess.TimeoutExpired(["ruff", "--version"], 5)])
def test_unavailable_version_does_not_fail(fp, monkeypatch, error):
    monkeypatch.setattr("dev.dull.wruff.runner.shutil.which", lambda _: "ruff")
    def fail(process):
        raise error
    fp.register(["ruff", "--version"], callback=fail)
    assert ruff_version() is None


@pytest.mark.parametrize("stage", ["discovery", "check"])
def test_process_failure_retains_command_output_and_status(fp, ruff_commands, stage):
    discovery, check = ruff_commands
    command = discovery if stage == "discovery" else check
    if stage == "check":
        fp.register(discovery, stdout="")
    fp.register(command, stdout="raw output", stderr="invalid configuration", returncode=2)
    with pytest.raises(subprocess.CalledProcessError) as caught:
        scan(["."], [], Scan(), {".github"})
    assert caught.value.cmd == command
    assert caught.value.returncode == 2
    assert caught.value.stdout == "raw output"
    assert caught.value.stderr == "invalid configuration"
