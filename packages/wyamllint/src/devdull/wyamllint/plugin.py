"""Advertise wyamllint without importing its CLI or running its linter."""

from devdull.common.tools import Tool

tool = Tool(
    name="wyamllint",
    description="YAML linting with yamllint",
    entry_point="devdull.wyamllint.cli:main",
    required_distributions=("yamllint",),
    required_executables=("yamllint",),
    report_filename="TEST-wyamllint.xml",
    supports_version=True,
)
