"""Register JSON validation without an external parser dependency."""

from dev.dull.common import Tool

tool = Tool(
    name="wjson",
    description="JSON validation and duplicate-key warnings",
    entry_point="dev.dull.wjson.cli:main",
    report_filename="TEST-wjson.xml",
    supports_version=True,
)
