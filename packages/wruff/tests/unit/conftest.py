"""Keep unit tests independent of installed tools and real child processes."""

import pytest
from pytest_subprocess import FakeProcess


@pytest.fixture(autouse=True)
def isolate_external_tools(monkeypatch: pytest.MonkeyPatch, fp: FakeProcess) -> None:  # pylint: disable=unused-argument
    # pytest-subprocess rejects every unregistered command. Tests may register
    # fake Ruff responses, but cannot accidentally execute a real program.
    """Implement the isolate external tools helper."""
    monkeypatch.setattr("devdull.wruff.runner.shutil.which", lambda _: None)
