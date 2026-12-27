"""Register Checkov without loading the Terraform scanner."""

from dev.dull.common import Tool
from dev.dull.common.tools import BackendSource

DEFAULT_REPORT = "TEST-wcheckov.xml"

tool = Tool(
    name="wcheckov",
    description="Terraform security checks with Checkov",
    entry_point="dev.dull.wcheckov.cli:main",
    required_executables=("checkov",),
    report_filename=DEFAULT_REPORT,
    supports_version=True,
    backend_sources=(
        BackendSource("checkov", "python-index", "https://pypi.org/simple/checkov/"),
    ),
)
