"""Register Pylint without importing the checker."""

# Tool descriptors intentionally expose the same capability fields.
# pylint: disable=duplicate-code

from devdull.common import Tool

DEFAULT_REPORT = "TEST-wpylint.xml"

tool = Tool(
    name="wpylint",
    description="Python static analysis with Pylint",
    entry_point="devdull.wpylint.cli:main",
    required_distributions=("pylint",),
    report_filename=DEFAULT_REPORT,
    accepts_platform_scope=True,
    supports_version=True,
    supports_pre_commit=True,
    pre_commit_suffixes=(".py", ".pyi"),
    pre_commit_excludes=("tests/", "**/tests/**"),
    supports_line_length=True,
)
