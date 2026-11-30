"""Advertise wamllnt without importing its CLI or running its linter."""

from dev.dull.common.tools import Tool

tool = Tool(
    name="wamllnt",
    description="YAML linting with yamllint",
    entry_point="dev.dull.wamllnt.cli:main",
    required_distributions=("yamllint",),
    required_executables=("yamllint",),
    report_filename="TEST-wamllnt.xml",
)
