"""Register mypy without importing the checker."""

# Tool descriptors intentionally expose the same capability fields.
# pylint: disable=duplicate-code

from devdull.common import Tool

DEFAULT_REPORT = "TEST-wmypy.xml"

tool = Tool(
    name="wmypy",
    description="Python type checking with mypy",
    entry_point="devdull.wmypy.cli:main",
    required_distributions=("mypy",),
    report_filename=DEFAULT_REPORT,
    accepts_platform_scope=True,
    supports_version=True,
    supports_pre_commit=True,
    pre_commit_suffixes=(".py", ".pyi"),
)
