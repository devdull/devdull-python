"""Register JSON validation without an external parser dependency."""

from devdull.common import Tool

tool = Tool(
    name="wjson",
    description="JSON validation and duplicate-key warnings",
    entry_point="devdull.wjson.cli:main",
    report_filename="TEST-wjson.xml",
    supports_version=True,
    supports_pre_commit=True,
    pre_commit_suffixes=(".json",),
)
