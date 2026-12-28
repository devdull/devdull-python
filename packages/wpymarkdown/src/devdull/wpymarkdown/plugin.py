"""Advertise wpymarkdown without importing its CLI or running its linter."""

from devdull.common.tools import Tool

tool = Tool(
    name="wpymarkdown",
    description="Markdown linting with PyMarkdown",
    entry_point="devdull.wpymarkdown.cli:main",
    required_distributions=("pymarkdownlnt",),
    required_executables=(),
    report_filename="TEST-wpymarkdown.xml",
    supports_version=True,
    supports_pre_commit=True,
    pre_commit_suffixes=(".md", ".markdown"),
)
