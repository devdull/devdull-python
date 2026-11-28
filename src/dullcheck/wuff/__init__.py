"""Wuff translates caller-configured Ruff results into per-file JUnit tests."""

from importlib.metadata import version

from dullcheck.wuff.constants import DISTRIBUTION_NAME

__version__ = version(DISTRIBUTION_NAME)
