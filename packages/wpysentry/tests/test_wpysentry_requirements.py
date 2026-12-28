"""Check the PySentry wrapper prerequisites."""

from collections.abc import Callable

import pytest


@pytest.mark.integration
def test_required_tools_are_available(
    check_tool_requirements: Callable[[str], None],
) -> None:
    """Test required tools are available."""
    check_tool_requirements("wpysentry")
