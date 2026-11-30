"""Advertise wuff without importing its CLI or running its linter."""

from dev.dull.common.tools import Tool

tool = Tool(
    name="wuff",
    description="Python linting with Ruff",
    entry_point="dev.dull.wuff.cli:main",
    required_distributions=("ruff",),
    required_executables=("ruff",),
    report_filename="TEST-ruff.xml",
)
