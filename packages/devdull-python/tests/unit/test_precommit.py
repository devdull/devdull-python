"""Test staged-file selection and controller global flags."""

import json
import tomllib
from argparse import Namespace
from collections.abc import Callable
from pathlib import Path

import pytest
from devdull.common import MAX_LINE_LENGTH
from devdull.common.discovery import is_project_excluded
from devdull.common.precommit import (
    PRE_COMMIT_PATHS_ENV,
    StagedInventory,
    resolve_scan_paths,
    staged_changes,
    staged_inventory,
    staged_paths,
)
from devdull.common.tools import Tool
from devdull.orchestrator import cli
from devdull.orchestrator.discovery import Capability
from git import Actor, Repo

pytestmark = pytest.mark.unit


def test_linter_line_lengths_match_common_policy() -> None:
    """Test linter line lengths match common policy."""
    root = Path(__file__).resolve().parents[4]
    with (root / "pyproject.toml").open("rb") as stream:
        project = tomllib.load(stream)
    expected = MAX_LINE_LENGTH
    assert project["tool"]["ruff"]["line-length"] == expected
    assert project["tool"]["pylint"]["format"]["max-line-length"] == expected
    markdown = project["tool"]["pymarkdown"]["plugins"]["md013"]
    assert markdown["enabled"] is False
    assert project["tool"]["yamllint"]["rules"]["line-length"] == "disable"


def test_staged_paths_include_only_existing_matching_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test staged paths include only existing matching changes."""
    repository = Repo.init(tmp_path)
    actor = Actor("Test", "test@example.invalid")
    keep = tmp_path / "keep.py"
    remove = tmp_path / "remove.py"
    keep.write_text("first\n", encoding="utf-8")
    remove.write_text("remove\n", encoding="utf-8")
    repository.index.add(["keep.py", "remove.py"])
    repository.index.commit("initial", author=actor, committer=actor)

    renamed = tmp_path / "renamed.py"
    keep.rename(renamed)
    remove.unlink()
    (tmp_path / "new.json").write_text("{}\n", encoding="utf-8")
    failure = tmp_path / "tests" / "failures" / "invalid.py"
    failure.parent.mkdir(parents=True)
    failure.write_text("invalid\n", encoding="utf-8")
    repository.index.add(["renamed.py", "new.json", "tests/failures/invalid.py"])
    repository.index.remove(["keep.py", "remove.py"])
    monkeypatch.chdir(tmp_path)

    assert staged_paths(suffixes=(".py", ".pyi")) == [str(renamed.resolve())]
    assert staged_changes() == [
        ("A", "new.json"),
        ("R", "renamed.py"),
    ]
    assert resolve_scan_paths([], True) == [
        str((tmp_path / "new.json").resolve()),
        str(renamed.resolve()),
    ]


def test_precommit_rejects_explicit_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test precommit rejects explicit paths."""
    Repo.init(tmp_path)
    monkeypatch.chdir(tmp_path)

    try:
        resolve_scan_paths(["example.py"], True)
    except ValueError as exc:
        assert str(exc) == "--pre-commit cannot be combined with explicit paths."
    else:
        raise AssertionError("explicit paths must be rejected")


def test_staged_paths_include_first_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test staged paths work before a repository has HEAD."""
    repository = Repo.init(tmp_path)
    source = tmp_path / "source.py"
    source.write_text("value = 1\n", encoding="utf-8")
    repository.index.add(["source.py"])
    monkeypatch.chdir(tmp_path)

    assert staged_changes() == [("A", "source.py")]


@pytest.mark.parametrize(
    "working_tree_contents", ["{}", None], ids=["edited", "deleted"]
)
def test_precommit_rejects_working_tree_changes_to_staged_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    working_tree_contents: str | None,
) -> None:
    """Reject a staged file if its working-tree copy was edited or removed."""
    repository = Repo.init(tmp_path)
    path = tmp_path / "staged file.json"
    path.write_text("{invalid json}", encoding="utf-8")
    repository.index.add([path.name])
    if working_tree_contents is None:
        path.unlink()
    else:
        path.write_text(working_tree_contents, encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValueError, match=r"unstaged changes: 'staged file\.json'"):
        staged_paths(suffixes=(".json",))

    assert staged_paths(suffixes=(".py",)) == []
    assert repository.git.show(f":{path.name}") == "{invalid json}"


def test_staged_paths_honor_wrapper_excludes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test staged paths honor wrapper excludes."""
    repository = Repo.init(tmp_path)
    actor = Actor("Test", "test@example.invalid")
    (tmp_path / "source.py").write_text("value = 1\n", encoding="utf-8")
    sample = tmp_path / "tests" / "intentional.py"
    sample.parent.mkdir()
    sample.write_text("misspelled = 1\n", encoding="utf-8")
    repository.index.add(["source.py", "tests/intentional.py"])
    repository.index.commit("initial", author=actor, committer=actor)
    (tmp_path / "source.py").write_text("value = 2\n", encoding="utf-8")
    (tmp_path / "tests" / "intentional.py").write_text(
        "misspelled_again = 1\n", encoding="utf-8"
    )
    repository.index.add(["source.py", "tests/intentional.py"])
    monkeypatch.chdir(tmp_path)

    assert staged_paths(
        suffixes=(".py",), excludes=("tests/intentional.py",)
    ) == [str((tmp_path / "source.py").resolve())]

    assert staged_paths(suffixes=(".py",), excludes=("tests/",)) == [
        str((tmp_path / "source.py").resolve())
    ]


def test_project_failure_paths_are_excluded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that project failure paths are excluded."""
    (tmp_path / "pyproject.toml").write_text(
        '[tool.devdull.discovery]\nexclude-paths = ["**/tests/failures/**"]\n',
        encoding="utf-8",
    )
    failure = tmp_path / "packages" / "sample" / "tests" / "failures" / "bad.py"
    failure.parent.mkdir(parents=True)
    failure.touch()
    monkeypatch.chdir(tmp_path)

    assert is_project_excluded(failure)


def test_generated_test_reports_are_excluded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test generated JUnit report files are excluded from project scans."""
    (tmp_path / "pyproject.toml").write_text(
        '[tool.devdull.discovery]\nexclude-paths = ["**/TEST-*.xml"]\n',
        encoding="utf-8",
    )
    report = tmp_path / "TEST-suite.xml"
    report.touch()
    source = tmp_path / "source.xml"
    source.touch()
    monkeypatch.chdir(tmp_path)

    assert is_project_excluded(report)
    assert not is_project_excluded(source)


def test_precommit_global_flag_runs_only_capable_tools(  # pylint: disable=too-many-locals
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Test precommit global flag runs only capable tools."""
    capable = Tool(
        name="capable",
        description="supports staged-file checks",
        entry_point="example:main",
        report_filename="TEST-capable.xml",
        supports_pre_commit=True,
        pre_commit_suffixes=(".py",),
    )
    legacy = Tool(
        name="legacy",
        description="does not support staged-file checks",
        entry_point="example:legacy",
    )
    capabilities = [
        Capability("capable", "example", "0.1.0", "/example", capable),
        Capability("legacy", "example", "0.1.0", "/example", legacy),
    ]
    observed: list[tuple[list[Capability], bool, Path]] = []
    monkeypatch.chdir(tmp_path)
    (tmp_path / "changed.py").write_text("value = 1\n", encoding="utf-8")
    repository = Repo.init(tmp_path)
    actor = Actor("Test", "test@example.invalid")
    repository.index.add(["changed.py"])
    repository.index.commit("initial", author=actor, committer=actor)
    (tmp_path / "changed.py").write_text("value = 2\n", encoding="utf-8")
    repository.index.add(["changed.py"])
    monkeypatch.setattr(cli, "discover", lambda: capabilities)
    inventory_calls = 0
    original_staged_inventory = staged_inventory

    def count_staged_inventory() -> StagedInventory:
        """Count controller-level Git inventory reads."""
        nonlocal inventory_calls
        inventory_calls += 1
        return original_staged_inventory()

    monkeypatch.setattr(cli, "staged_inventory", count_staged_inventory)
    monkeypatch.setattr(
        cli,
        "ProjectCoverage",
        type(
            "Coverage",
            (),
            {
                "create": staticmethod(lambda *_args: None)
            },
        ),
    )
    def run(
        selected: list[Capability], args: Namespace, _coverage: object, _scope: object
    ) -> int:
        """Capture the tools and options selected for the pre-commit scan."""
        observed.append((selected, args.pre_commit, args.output_dir))
        return 0

    monkeypatch.setattr(cli, "_run", run)

    assert cli.main(["--pre-commit"]) == 0
    assert len(observed) == 1
    selected, pre_commit, output_dir = observed[0]
    assert [item.name for item in selected] == ["capable"]
    assert pre_commit is True
    assert inventory_calls == 1
    assert output_dir.name.startswith("devdull-pre-commit-")
    output = capsys.readouterr().out
    assert "staged files checked:" in output
    assert " M changed.py" in output


def test_precommit_worker_receives_exact_staged_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pass validated staged paths to workers instead of rescanning Git."""
    tool = Tool(
        name="example",
        description="supports staged files",
        entry_point="example:main",
        report_filename="TEST-example.xml",
        supports_pre_commit=True,
        pre_commit_suffixes=(".py",),
    )
    paths = [str(tmp_path / "one.py"), str(tmp_path / "two.py")]

    arguments = cli._worker_arguments(  # pylint: disable=protected-access
        tool, None, True
    )

    assert arguments == ["--pre-commit"]
    monkeypatch.setenv(PRE_COMMIT_PATHS_ENV, json.dumps(paths))
    assert resolve_scan_paths([], True) == paths


def test_precommit_global_flag_passes_when_head_has_no_owned_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test precommit global flag passes when head has no owned files."""
    actor = Actor("Test", "test@example.invalid")
    repository = Repo.init(tmp_path)
    (tmp_path / "README.md").write_text("# Ready\n", encoding="utf-8")
    repository.index.add(["README.md"])
    repository.index.commit("initial", author=actor, committer=actor)
    capability = Capability(
        "python-only",
        "example",
        "0.1.0",
        str(tmp_path),
        Tool(
            "python-only",
            "supports Python files",
            "example:main",
            supports_pre_commit=True,
            pre_commit_suffixes=(".py",),
        ),
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "discover", lambda: [capability])

    assert cli.main(["--pre-commit"]) == 0
    assert (
        "No installed tool has staged files to inspect." in capsys.readouterr().out
    )


def test_precommit_progress_names_tool_and_percentage(  # pylint: disable=protected-access
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Test precommit progress names tool and percentage."""
    print("ruff: ", end="", flush=True)
    cli._print_precommit_result(
        cli._RunStatus.FAILED,
        (1, 4),
        "4/10 [40.0%]",
        (1, 2, 1, 0, 4, 7),
        1.25,
    )

    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        (
            "ruff: failed [ 25%] [#####---------------] (1/4)"
            " | Files covered: 4/10 [40.0%] | Time: 1.2s"
            " | Files: 1 passed, 2 failed, 1 skipped, 0 errors, 4 warnings "
            "(7 diagnostics)"
        ),
    ]


def test_precommit_does_not_print_wrapper_diagnostic_blocks(  # pylint: disable=protected-access
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test precommit does not print wrapper diagnostic blocks."""
    capability = Capability(
        "example",
        "example",
        "0.1.0",
        "/example",
        Tool(
            "example",
            "example checker",
            "example:main",
            report_filename="TEST-example.xml",
            supports_pre_commit=True,
            pre_commit_suffixes=(".py",),
        ),
    )
    args = type(
        "Args",
        (),
        {
            "jobs": 1,
            "pre_commit": True,
            "fail_fast": False,
            "summary_markdown": None,
        },
    )()
    coverage = type(
        "Coverage",
        (),
        {
            "root": Path.cwd(),
            "output_dir": None,
            "record": lambda self, _index: None,
            "labels": {0: "1/1 [100.0%]"},
            "reports": {},
        },
    )()
    monkeypatch.setattr(cli, "_print_run_start", lambda *_args: None)
    monkeypatch.setattr(
        cli,
        "_invoke",
        lambda *_args: (
            1,
            cli._RunStatus.FAILED,
            "secret diagnostic detail\n",
            "secret stderr detail\n",
        ),
    )

    assert cli._run([capability], args, coverage, None) == 1
    output = capsys.readouterr()
    assert "secret diagnostic detail" not in output.out
    assert "secret stderr detail" not in output.err
    assert "xample: failed [100%]" in output.out
    assert "(1/1)" in output.out
    assert "Files covered:" in output.out
    assert "checking example" not in output.out


def test_file_totals_are_read_from_reports(  # pylint: disable=protected-access
    tmp_path: Path,
) -> None:
    """Test summary totals aggregate each JUnit report outcome."""
    report = tmp_path / "TEST-example.xml"
    report.write_text(
        """<testsuites><testsuite>
<testcase name=\"passed\"/>
<testcase name=\"warning\"><system-out>Warnings:
warning

[{}, {}, {}]</system-out></testcase>
<testcase name=\"failed\"><failure>[{}, {}]</failure></testcase>
<testcase name=\"skipped\"><skipped/></testcase>
<testcase name=\"error\"><error/></testcase>
</testsuite></testsuites>""",
        encoding="utf-8",
    )

    assert cli._file_totals([report]) == (2, 1, 1, 1, 3, 2)


@pytest.mark.parametrize("code", [1, 2, 7])
def test_precommit_continues_after_any_nonzero_status(  # pylint: disable=protected-access
    code: int,
) -> None:
    """Test precommit continues after any nonzero status."""
    assert not cli._should_stop(True, True, code)


def test_regular_run_fail_fast_continues_after_findings(  # pylint: disable=protected-access
) -> None:
    """Test regular run fail fast continues after findings."""
    assert not cli._should_stop(  # pylint: disable=protected-access
        True, False, 1
    )
    assert cli._should_stop(True, False, 2)  # pylint: disable=protected-access


def test_outdated_global_flag_uses_outdated_workflow(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test outdated global flag uses outdated workflow."""
    observed: list[tuple[list[Capability], bool]] = []
    capability = Capability(
        "example",
        "example",
        "0.1.0",
        "/example",
        Tool("example", "example", "example:main"),
    )
    monkeypatch.setattr(cli, "discover", lambda: [capability])
    def show_outdated(
        selected: list[Capability],
        _versions: Callable[[Capability], dict[str, str | None]],
        *,
        as_json: bool,
    ) -> int:
        """Capture the controller's release lookup options."""
        observed.append((selected, as_json))
        return 0

    monkeypatch.setattr(cli, "show_outdated", show_outdated)

    assert cli.main(["--outdated"]) == 0
    assert len(observed) == 1
    selected, as_json = observed[0]
    assert [item.name for item in selected] == ["example"]
    assert as_json is False
