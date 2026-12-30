"""Exercise read-only backend comparisons with mocked release sources."""

import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from devdull.common import Tool
from devdull.common.tools import BackendSource
from devdull.orchestrator import outdated, releases
from devdull.orchestrator.cli import main
from devdull.orchestrator.discovery import Capability
from packaging.specifiers import SpecifierSet
from packaging.version import Version

pytestmark = pytest.mark.unit


def _capability(
    name: str,
    *,
    backend_sources: tuple[BackendSource, ...] = (),
    required_distributions: tuple[str, ...] = (),
) -> Capability:
    """Implement the  capability helper."""
    tool = Tool(
        name,
        "Checks",
        f"{name}:main",
        supports_version=True,
        backend_sources=backend_sources,
        required_distributions=required_distributions,
    )
    return Capability(name, name, "1.0", ".", tool)


def test_outdated_compares_each_backend_and_intersects_constraints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test outdated compares each backend and intersects constraints."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "pyproject.toml").write_text(
        '[tool.devdull.outdated.ruff]\nsource = "https://mirror.example/simple/ruff/"\n'
        'constraint = "<3"\n',
        encoding="utf-8",
    )
    terraform = _capability(
        "wterraform",
        backend_sources=(
            BackendSource("terraform", "hashicorp", "https://example.org/terraform"),
            BackendSource("tflint", "github", "https://example.org/tflint"),
        ),
    )
    ruff = _capability("wruff", required_distributions=("ruff",))
    monkeypatch.setattr("devdull.orchestrator.cli.discover", lambda: [terraform, ruff])
    monkeypatch.setattr(outdated, "requires", lambda _: ["ruff==1.0"])
    installed = {
        "wterraform": {"terraform": "1.0", "tflint": "2.0"},
        "wruff": {"ruff": "1.0"},
    }

    def run(command: list[str], **_options: object) -> subprocess.CompletedProcess[str]:
        """Implement the run helper."""
        wrapper = command[-2]
        assert command[-1] == "--version"
        output = json.dumps(
            {"name": wrapper, "version": "1.0", "backends": installed[wrapper]}
        )
        return subprocess.CompletedProcess(command, 0, output, "")

    def newest(
        source: BackendSource, constraint: SpecifierSet, *, local_python: bool
    ) -> Version:
        """Implement the newest helper."""
        if source.name == "ruff":
            assert local_python
            assert source.url == "https://mirror.example/simple/ruff/"
            assert constraint.contains("1.0")
            assert not constraint.contains("2.0")
            assert not constraint.contains("3.0")
        return Version(
            {"ruff": "1.0", "terraform": "1.0", "tflint": "2.1"}[source.name]
        )

    monkeypatch.setattr("devdull.orchestrator.cli.subprocess.run", run)
    monkeypatch.setattr(outdated, "newest_release", newest)
    assert main(["--outdated", "--json"]) == 0
    rows = {
        row["backend"]: row for row in json.loads(capsys.readouterr().out)["backends"]
    }
    assert rows["ruff"]["status"] == rows["terraform"]["status"] == "CURRENT"
    assert rows["tflint"]["status"] == "OUTDATED"
    assert rows["tflint"]["installed"] == "2.0"
    assert rows["tflint"]["latest_allowed"] == "2.1"


def test_outdated_reports_lookup_failure_and_continues(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test outdated reports lookup failure and continues."""
    monkeypatch.chdir(tmp_path)
    tool = _capability(
        "wrapper",
        backend_sources=(
            BackendSource("failed", "python-index", "https://example.org/failed/"),
            BackendSource("ok", "python-index", "https://example.org/ok/"),
        ),
    )

    def newest(source: BackendSource, *_args: object, **_options: object) -> Version:
        """Implement the newest helper."""
        if source.name == "failed":
            raise TimeoutError("request timed out")
        return Version("1.0")

    monkeypatch.setattr(outdated, "newest_release", newest)
    monkeypatch.setattr(outdated, "requires", lambda _: [])
    assert (
        outdated.show_outdated(
            [tool], lambda _: {"failed": "1.0", "ok": "1.0"}, as_json=False
        )
        == 2
    )
    captured = capsys.readouterr()
    assert "wrapper/failed: request timed out" in captured.err
    assert "ERROR" in captured.out and "CURRENT" in captured.out


def test_python_index_filters_yanked_prerelease_incompatible_and_out_of_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test python index filters yanked prerelease incompatible and out of range."""
    files = [
        {"filename": "example-1.2-py3-none-any.whl"},
        {"filename": "example-1.3-py3-none-any.whl", "requires-python": ">=99"},
        {"filename": "example-1.4-py3-none-any.whl", "yanked": True},
        {"filename": "example-1.5-py3-none-never.whl"},
        {"filename": "example-1.6rc1-py3-none-any.whl"},
        {"filename": "example-2.0-py3-none-any.whl"},
    ]
    monkeypatch.setattr(releases, "_get_json", lambda *_: ({"files": files}, ""))
    source = BackendSource(
        "example", "python-index", "https://example.org/simple/example/"
    )
    assert releases.newest_release(
        source, SpecifierSet("<2"), local_python=True
    ) == Version("1.2")
    assert releases.newest_release(
        source, SpecifierSet("==1.4"), local_python=True
    ) == Version("1.4")


def test_native_releases_use_platform_assets_and_github_pagination(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test native releases use platform assets and github pagination."""
    monkeypatch.setattr(releases, "_native_platform", lambda: ("linux", "amd64"))
    github = BackendSource("tflint", "github", "https://example.org/tflint")
    terraform = replace(
        github, name="terraform", kind="hashicorp", url="https://example.org/terraform"
    )
    asset = {"name": "tflint_linux_amd64.zip"}
    pages = {
        terraform.url: (
            {
                "versions": {
                    "1.1": {
                        "version": "1.1",
                        "builds": [{"os": "linux", "arch": "amd64"}],
                    },
                    "1.2": {
                        "version": "1.2",
                        "builds": [{"os": "linux", "arch": "arm64"}],
                    },
                }
            },
            "",
        ),
        github.url
        + "?per_page=100": (
            [
                {"tag_name": "v3.0", "assets": [asset]},
                {"tag_name": "v2.5", "assets": [{"name": "tflint_linux_arm64.zip"}]},
                {"tag_name": "v2.4", "prerelease": True, "assets": [asset]},
            ],
            '<https://example.org/tflint?page=2>; rel="next"',
        ),
        github.url + "?page=2": ([{"tag_name": "v2.3", "assets": [asset]}], ""),
    }
    monkeypatch.setattr(releases, "_get_json", lambda url, _: pages[url])
    assert releases.newest_release(
        terraform, SpecifierSet(), local_python=False
    ) == Version("1.1")
    assert releases.newest_release(
        github, SpecifierSet("<3"), local_python=False
    ) == Version("2.3")
