"""Keep unit tests independent of installed tools and real child processes."""

import pytest


@pytest.fixture(autouse=True)
def isolate_external_tools(monkeypatch, fp):
    # pytest-subprocess rejects every unregistered command. Tests may register
    # fake Ruff responses, but cannot accidentally execute a real program.
    monkeypatch.setattr("dullcheck.wuff.runner.shutil.which", lambda _: None)
