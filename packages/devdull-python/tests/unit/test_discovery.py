"""Test metadata discovery independently of installed tools."""

from importlib.metadata import PackageNotFoundError
from pathlib import Path
from types import SimpleNamespace
from typing import Never

import pytest
from devdull.common import TOOL_ENTRY_POINT_GROUP, Tool
from devdull.orchestrator.discovery import discover

pytestmark = pytest.mark.unit


def provider(
    name: str, descriptor: object = None, error: Exception | None = None
) -> SimpleNamespace:
    """Implement the provider helper."""

    def load() -> object:
        """Implement the load helper."""
        if error:
            raise error
        return (
            descriptor
            if descriptor is not None
            else Tool(name, "Sample checks", "sample:main")
        )

    return SimpleNamespace(
        name=name,
        load=load,
        dist=SimpleNamespace(
            metadata={"Name": f"sample-{name}"},
            version="1.2.3",
            locate_file=lambda _: "/installed/packages",
        ),
    )


def test_metadata_discovery_is_sorted_and_records_origin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test metadata discovery is sorted and records origin."""

    def entry_points(*, group: str) -> list[SimpleNamespace]:
        """Implement the entry points helper."""
        assert group == TOOL_ENTRY_POINT_GROUP
        return [provider("second"), provider("first")]

    monkeypatch.setattr(
        "devdull.orchestrator.discovery.metadata.entry_points", entry_points
    )
    capabilities = discover()
    assert [item.name for item in capabilities] == ["first", "second"]
    assert capabilities[0].distribution == "sample-first"
    assert capabilities[0].version == "1.2.3"
    assert capabilities[0].location == str(Path("/installed/packages").resolve())
    assert all(not item.problem for item in capabilities)


@pytest.mark.parametrize(
    "registration,message",
    [
        (
            provider("bad", error=RuntimeError("plugin import failed")),
            "plugin import failed",
        ),
        (provider("bad", object()), "must provide a Tool"),
        (
            provider("bad", Tool("different", "wrong name", "sample:main")),
            "registered name",
        ),
    ],
)
def test_broken_registration_does_not_hide_other_tools(
    monkeypatch: pytest.MonkeyPatch, registration: SimpleNamespace, message: str
) -> None:
    """Test broken registration does not hide other tools."""
    monkeypatch.setattr(
        "devdull.orchestrator.discovery.metadata.entry_points",
        lambda **_: [registration, provider("good")],
    )
    bad, good = discover()
    assert message in bad.problem
    assert not good.problem


def test_missing_requirements_are_listed_together(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test missing requirements are listed together."""
    tool = Tool(
        "sample",
        "checks",
        "sample:main",
        ("missing-package",),
        ("missing-exe", "present-exe"),
    )
    monkeypatch.setattr(
        "devdull.orchestrator.discovery.metadata.entry_points",
        lambda **_: [provider("sample", tool)],
    )

    def missing_version(name: str) -> Never:
        """Implement the missing version helper."""
        raise PackageNotFoundError(name)

    monkeypatch.setattr(
        "devdull.orchestrator.discovery.metadata.version", missing_version
    )
    monkeypatch.setattr(
        "devdull.orchestrator.discovery.shutil.which",
        lambda name: "/bin/present" if name == "present-exe" else None,
    )
    (capability,) = discover()
    assert "Missing distribution: missing-package" in capability.problem
    assert "Executable not on PATH: missing-exe" in capability.problem
    assert capability.executables == ("present-exe: /bin/present",)


def test_duplicate_names_are_unavailable_and_not_loaded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test duplicate names are unavailable and not loaded."""
    registrations = [
        provider("same", error=AssertionError("must not load")) for _ in range(2)
    ]
    monkeypatch.setattr(
        "devdull.orchestrator.discovery.metadata.entry_points",
        lambda **_: registrations,
    )
    assert all(item.problem == "Duplicate tool registration" for item in discover())
