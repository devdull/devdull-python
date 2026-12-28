"""Check that the installed controller can be launched from PATH."""

import shutil

import pytest


@pytest.mark.integration
def test_controller_is_on_path() -> None:
    """Test controller is on path."""
    assert shutil.which(
        "devdull"
    ), "devdull is not on PATH. Install and activate the workspace."
