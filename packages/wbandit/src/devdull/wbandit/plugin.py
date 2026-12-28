"""Advertise wbandit without importing its CLI or running its linter."""

from devdull.common.tools import Tool

tool = Tool(
    name="wbandit",
    description="Python security checks with Bandit",
    entry_point="devdull.wbandit.cli:main",
    required_distributions=("bandit",),
    required_executables=("bandit",),
    report_filename="TEST-wbandit.xml",
    accepts_platform_scope=True,
    supports_version=True,
    supports_pre_commit=True,
    pre_commit_suffixes=(".py", ".pyi"),
)
