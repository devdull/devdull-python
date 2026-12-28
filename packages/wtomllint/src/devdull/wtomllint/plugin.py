"""Register TOML checks without loading tomllint."""

from devdull.common.tools import Tool

DEFAULT_REPORT = "TEST-wtomllint.xml"

tool = Tool(
    name="wtomllint",
    description="TOML syntax checking with tomllint",
    entry_point="devdull.wtomllint.cli:main",
    required_distributions=("tomllint",),
    report_filename=DEFAULT_REPORT,
    accepts_platform_scope=True,
    supports_version=True,
    supports_pre_commit=True,
    pre_commit_suffixes=(".toml",),
)
