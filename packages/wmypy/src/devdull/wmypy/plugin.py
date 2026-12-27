"""Register mypy without importing the checker."""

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
)
