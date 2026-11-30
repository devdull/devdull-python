"""Wuff translates caller-configured Ruff results into per-file JUnit tests."""

from importlib.metadata import version

from dev.dull.wuff.common.constants import WUFF_DISTRIBUTION_NAME

__version__ = version(WUFF_DISTRIBUTION_NAME)
