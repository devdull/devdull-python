"""Register the Wlineend example without loading its scan implementation."""

from devdull.common import Tool

TOOL_NAME = "wlineend"
DEFAULT_REPORT = "TEST-wlineend.xml"

tool = Tool(
    name=TOOL_NAME,
    description="Check final newlines in UTF-8 text files",
    entry_point="devdull.wlineend.cli:main",
    report_filename=DEFAULT_REPORT,
    supports_version=True,
    supports_pre_commit=True,
    pre_commit_suffixes=(".txt",),
)
