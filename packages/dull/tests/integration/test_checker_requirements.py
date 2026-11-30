"""Fail explicitly when installed checkers cannot access their requested tools."""

import shutil
from importlib.metadata import EntryPoint, PackageNotFoundError, entry_points, version

import pytest
from dev.dull.common import TOOL_ENTRY_POINT_GROUP, Tool

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(
    "provider",
    sorted(entry_points(group=TOOL_ENTRY_POINT_GROUP), key=lambda point: point.name),
    ids=lambda point: point.name,
)
def test_checker_requirements_are_available(provider):
    """Use registration metadata so newly installed checkers are covered too."""
    tool = provider.load()
    assert isinstance(tool, Tool), f"{provider.name}: invalid tool registration"
    missing = [name for name in tool.required_executables if shutil.which(name) is None]
    assert not missing, (
        f"{tool.name}: required executable(s) not found on PATH: {', '.join(missing)}. "
        "Install them and activate the environment before running integration tests."
    )
    for name in tool.required_distributions:
        try:
            version(name)
        except PackageNotFoundError:
            pytest.fail(
                f"{tool.name}: required Python distribution not installed: {name}"
            )
    # API-only tools need imports, not an unused command-line executable.
    backend = EntryPoint(
        name=tool.name, value=tool.entry_point, group="console_scripts"
    ).load()
    assert callable(backend), f"{tool.name}: checker entry point is not callable"
