"""Register Checkov without loading the Terraform scanner."""

from devdull.common import Tool
from devdull.common.tools import BackendSource

DEFAULT_REPORT = "TEST-wcheckov.xml"

tool = Tool(
    name="wcheckov",
    description="Terraform security checks with Checkov",
    entry_point="devdull.wcheckov.cli:main",
    required_executables=("checkov",),
    report_filename=DEFAULT_REPORT,
    supports_version=True,
    supports_pre_commit=True,
    pre_commit_suffixes=(".tf",),
    backend_sources=(
        BackendSource("checkov", "python-index", "https://pypi.org/simple/checkov/"),
    ),
)
