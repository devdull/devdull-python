"""Register JSON validation without an external parser dependency."""

from dev.dull.common import Tool

tool = Tool(
    name="wson",
    description="JSON validation and duplicate-key warnings",
    entry_point="dev.dull.wson.cli:main",
    report_filename="TEST-wson.xml",
)
