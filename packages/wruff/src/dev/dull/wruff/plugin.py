"""Advertise wruff without importing its CLI or running its linter."""

from dev.dull.common.tools import Tool

tool = Tool(
    name="wruff",
    description="Python linting with Ruff",
    entry_point="dev.dull.wruff.cli:main",
    required_distributions=("ruff",),
    required_executables=("ruff",),
    report_filename="TEST-wruff.xml",
    accepts_platform_scope=True,
    supports_version=True,
)
