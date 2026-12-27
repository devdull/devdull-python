"""Register Pylint without importing the checker."""

from dev.dull.common import Tool

DEFAULT_REPORT = "TEST-wpylint.xml"

tool = Tool(
    name="wpylint",
    description="Python static analysis with Pylint",
    entry_point="dev.dull.wpylint.cli:main",
    required_distributions=("pylint",),
    report_filename=DEFAULT_REPORT,
    accepts_platform_scope=True,
    supports_version=True,
)
