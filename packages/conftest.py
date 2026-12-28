"""Share prerequisite checks across the wrapper integration tests."""

import shutil
from collections.abc import Callable
from importlib.metadata import EntryPoint, PackageNotFoundError, entry_points, version

import pytest
from devdull.common import TOOL_ENTRY_POINT_GROUP, Tool


@pytest.fixture
def check_tool_requirements() -> Callable[[str], None]:
    """Check a wrapper's installed registration and mandatory backends."""

    def check(name: str) -> None:
        providers = entry_points(group=TOOL_ENTRY_POINT_GROUP, name=name)
        assert (
            len(providers) == 1
        ), f"{name}: expected exactly one installed tool registration"
        tool = next(iter(providers)).load()
        assert (
            isinstance(tool, Tool) and tool.name == name
        ), f"{name}: invalid tool registration"

        missing = [
            executable
            for executable in tool.required_executables
            if not shutil.which(executable)
        ]
        assert not missing, (
            f"{name}: required executable(s) not found on PATH: "
            f"{', '.join(missing)}. "
            "Install them and activate the environment before running "
            "integration tests."
        )
        for distribution in tool.required_distributions:
            try:
                version(distribution)
            except PackageNotFoundError:
                pytest.fail(
                    f"{name}: required Python distribution not installed: "
                    f"{distribution}"
                )

        entry = EntryPoint(name=name, value=tool.entry_point, group="console_scripts")
        assert callable(entry.load()), f"{name}: checker entry point is not callable"

    return check
