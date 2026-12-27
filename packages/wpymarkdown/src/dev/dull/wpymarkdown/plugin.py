"""Advertise wpymarkdown without importing its CLI or running its linter."""

from dev.dull.common.tools import Tool

tool = Tool(
    name="wpymarkdown",
    description="Markdown linting with PyMarkdown",
    entry_point="dev.dull.wpymarkdown.cli:main",
    required_distributions=("pymarkdownlnt",),
    required_executables=(),
    report_filename="TEST-wpymarkdown.xml",
    supports_version=True,
)
