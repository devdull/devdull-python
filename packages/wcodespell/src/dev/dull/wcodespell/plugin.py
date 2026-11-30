"""Advertise wcodespell without importing its CLI or running its linter."""

from dev.dull.common.tools import Tool

tool = Tool(
    name="wcodespell",
    description="Spelling checks with codespell",
    entry_point="dev.dull.wcodespell.cli:main",
    required_distributions=("codespell",),
    required_executables=("codespell",),
    report_filename="TEST-wcodespell.xml",
)
