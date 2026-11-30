"""Advertise wandit without importing its CLI or running its linter."""

from dev.dull.common.tools import Tool

tool = Tool(
    name="wandit",
    description="Python security checks with Bandit",
    entry_point="dev.dull.wandit.cli:main",
    required_distributions=("bandit",),
    required_executables=("bandit",),
    report_filename="TEST-wandit.xml",
)
