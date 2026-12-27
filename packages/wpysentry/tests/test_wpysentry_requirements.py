"""Check the PySentry wrapper prerequisites."""

import pytest


@pytest.mark.integration
def test_required_tools_are_available(check_tool_requirements):
    check_tool_requirements("wpysentry")
