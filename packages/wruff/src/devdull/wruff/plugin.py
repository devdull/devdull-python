"""Advertise wruff without importing its CLI or running its linter."""

from devdull.common.tools import Tool

tool = Tool(
    name="wruff",
    description="Python linting with Ruff",
    entry_point="devdull.wruff.cli:main",
    required_distributions=("ruff",),
    required_executables=("ruff",),
    report_filename="TEST-wruff.xml",
    accepts_platform_scope=True,
    supports_version=True,
    supports_pre_commit=True,
    pre_commit_suffixes=(".py", ".pyi"),
    supports_line_length=True,
)
