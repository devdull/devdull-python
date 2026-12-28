"""Tests for runner."""

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Never

import pytest
from devdull.wruff.runner import (
    Scan,
    hidden_exclusion_option,
    ruff_version,
    scan,
    validate_options,
)
from pytest_subprocess import FakeProcess

pytestmark = pytest.mark.unit


@pytest.fixture(name="ruff_commands")
def fixture_ruff_commands(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[list[str], list[str]]:
    """Provide the ruff commands fixture."""
    monkeypatch.setattr("devdull.wruff.runner.shutil.which", lambda _: "ruff")
    return (
        [
            "ruff",
            "check",
            hidden_exclusion_option({".github"}),
            "--no-fix",
            "--no-fix-only",
            "--show-files",
            "--",
            ".",
        ],
        [
            "ruff",
            "check",
            hidden_exclusion_option({".github"}),
            "--no-fix",
            "--no-fix-only",
            "--output-format",
            "json",
            "--",
            ".",
        ],
    )


@pytest.mark.parametrize(
    "options",
    [
        ["--fix"],
        ["--add-noqa"],
        ["--diff"],
        ["--watch"],
        ["--output-file=x"],
        ["--output-format=json"],
        ["--exit-zero"],
        ["@args.txt"],
        ["--show-files"],
        ["--fix-only"],
        ["--add-noqa=reason"],
        ["--statistics"],
        ["--"],
        ["-w"],
        ["-qw"],
        ["-oreport.json"],
        ["-o", "report.json"],
        ["-e"],
        ["-h"],
    ],
)
def test_rejects_incompatible_options(options: list[str]) -> None:
    """Test rejects incompatible options."""
    with pytest.raises(ValueError):
        validate_options(options)


def test_preserves_caller_options() -> None:
    """Test preserves caller options."""
    validate_options(
        ["--config", "lint.select=['F']", "--exclude=vendor", "--no-preview"]
    )


@pytest.mark.parametrize(
    "options",
    [
        ["--future-lint-option", "value"],
        ["--future-flag"],
        ["--config"],
        ["--select="],
        ["--isolated=true"],
        ["-nq"],
    ],
)
def test_leaves_lint_option_validation_to_ruff(options: list[str]) -> None:
    """Test leaves lint option validation to ruff."""
    validate_options(options)


def test_new_lint_options_are_forwarded_unchanged(
    fp: FakeProcess, ruff_commands: tuple[list[str], list[str]]
) -> None:
    """Test new lint options are forwarded unchanged."""
    options = ["--future-lint-option", "value", "--future-flag"]
    discovery, check = (
        [*command[:2], *options, *command[2:]] for command in ruff_commands
    )
    fp.register(discovery, stdout="")
    fp.register(check, stdout="[]")
    scan(["."], options, Scan(), {".github"})
    assert list(fp.calls) == [discovery, check]


def test_forwarded_arguments_do_not_add_an_empty_path_separator(
    fp: FakeProcess, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test forwarded arguments do not add an empty path separator."""
    monkeypatch.setattr("devdull.wruff.runner.shutil.which", lambda _: "ruff")
    common = [
        "ruff",
        "check",
        "src",
        "--ignore",
        "F841",
        hidden_exclusion_option({".github"}),
        "--no-fix",
        "--no-fix-only",
    ]
    discovery = [*common, "--show-files"]
    check = [*common, "--output-format", "json"]
    fp.register(discovery, stdout="")
    fp.register(check, stdout="[]")
    result = Scan()
    scan([], ["src", "--ignore", "F841"], result, {".github"})
    assert [run.arguments for run in result.commands] == [discovery, check]
    assert all("--" not in run.arguments for run in result.commands)


def test_commands_record_their_own_elapsed_time(
    fp: FakeProcess,
    ruff_commands: tuple[list[str], list[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test commands record their own elapsed time."""
    ticks = iter([10.0, 10.14, 20.0, 20.26])
    monkeypatch.setattr(
        "devdull.wruff.runner.time", SimpleNamespace(perf_counter=lambda: next(ticks))
    )
    discovery, check = ruff_commands
    fp.register(discovery, stdout="")
    fp.register(check, stdout="[]")
    result = Scan()
    scan(["."], [], result, {".github"})
    assert [run.name for run in result.commands] == ["show files", "json"]
    assert [run.elapsed for run in result.commands] == pytest.approx([0.14, 0.26])


def test_missing_ruff(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test missing ruff."""
    monkeypatch.setattr("devdull.wruff.runner.shutil.which", lambda _: None)
    with pytest.raises(FileNotFoundError, match="PATH"):
        scan(["."], [], Scan(), {".github"})


@pytest.mark.parametrize("paths", [["-"], ["@args.txt"], ["--fix"]])
def test_rejects_non_filesystem_inputs(paths: list[str]) -> None:
    """Test rejects non filesystem inputs."""
    with pytest.raises(ValueError, match="filesystem"):
        scan(paths, [], Scan(), {".github"})


@pytest.mark.parametrize(
    "stdout,code",
    [
        ("oops", 0),
        ("{}", 0),
        ("[{}]", 1),
        ("[]", 1),
        (json.dumps([{"filename": "x.py", "message": "bad"}]), 1),
    ],
)
def test_invalid_diagnostics_do_not_lose_discovery(
    fp: FakeProcess,
    ruff_commands: tuple[list[str], list[str]],
    tmp_path: Path,
    stdout: str,
    code: int,
) -> None:
    """Test invalid diagnostics do not lose discovery."""
    discovery, check = ruff_commands
    fp.register(discovery, stdout=str(tmp_path / "x.py") + "\n")
    fp.register(check, stdout=stdout, returncode=code)
    result = Scan()
    with pytest.raises(ValueError):
        scan(["."], [], result, {".github"})
    assert result.files == [str(tmp_path / "x.py")]
    assert list(fp.calls) == [discovery, check]
    assert [run.arguments for run in result.commands] == [discovery, check]


def test_execution_error(
    fp: FakeProcess, ruff_commands: tuple[list[str], list[str]]
) -> None:
    """Test execution error."""

    def fail(process: object) -> Never:
        """Implement the fail helper."""
        raise OSError("permission denied")

    discovery, _ = ruff_commands
    fp.register(discovery, callback=fail)
    with pytest.raises(OSError, match="permission denied"):
        scan(["."], [], Scan(), {".github"})
    assert list(fp.calls) == [discovery]


@pytest.mark.parametrize(
    "error",
    [PermissionError("denied"), subprocess.TimeoutExpired(["ruff", "--version"], 5)],
)
def test_unavailable_version_does_not_fail(
    fp: FakeProcess,
    monkeypatch: pytest.MonkeyPatch,
    error: OSError | subprocess.TimeoutExpired,
) -> None:
    """Test unavailable version does not fail."""
    monkeypatch.setattr("devdull.wruff.runner.shutil.which", lambda _: "ruff")

    def fail(process: object) -> Never:
        """Implement the fail helper."""
        raise error

    fp.register(["ruff", "--version"], callback=fail)
    assert ruff_version() is None


@pytest.mark.parametrize("stage", ["discovery", "check"])
def test_process_failure_retains_command_output_and_status(
    fp: FakeProcess, ruff_commands: tuple[list[str], list[str]], stage: str
) -> None:
    """Test process failure retains command output and status."""
    discovery, check = ruff_commands
    command = discovery if stage == "discovery" else check
    if stage == "check":
        fp.register(discovery, stdout="")
    fp.register(
        command, stdout="raw output", stderr="invalid configuration", returncode=2
    )
    with pytest.raises(subprocess.CalledProcessError) as caught:
        scan(["."], [], Scan(), {".github"})
    assert caught.value.cmd == command
    assert caught.value.returncode == 2
    assert caught.value.stdout == "raw output"
    assert caught.value.stderr == "invalid configuration"
