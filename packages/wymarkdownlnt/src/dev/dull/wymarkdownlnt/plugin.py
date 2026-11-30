"""Advertise wymarkdownlnt without importing its CLI or running its linter."""

from dev.dull.common.tools import Tool

tool = Tool(
    name="wymarkdownlnt",
    description="Markdown linting with PyMarkdown",
    entry_point="dev.dull.wymarkdownlnt.cli:main",
    required_distributions=("pymarkdownlnt",),
    required_executables=(),
    report_filename="TEST-wymarkdownlnt.xml",
)
