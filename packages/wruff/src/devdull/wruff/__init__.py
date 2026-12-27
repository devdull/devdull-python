"""Wruff translates caller-configured Ruff results into per-file JUnit tests."""

from importlib.metadata import version

from devdull.wruff.common.constants import WRUFF_DISTRIBUTION_NAME

__version__ = version(WRUFF_DISTRIBUTION_NAME)
