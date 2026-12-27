"""Register Terraform checks without loading either external tool."""

from dev.dull.common import Tool
from dev.dull.common.tools import BackendSource

tool = Tool(
    name="wterraform",
    description="Terraform formatting and TFLint checks",
    entry_point="dev.dull.wterraform.cli:main",
    required_executables=("terraform", "tflint"),
    report_filename="TEST-wterraform.xml",
    supports_version=True,
    backend_sources=(
        BackendSource(
            "terraform",
            "hashicorp",
            "https://releases.hashicorp.com/terraform/index.json",
        ),
        BackendSource(
            "tflint",
            "github",
            "https://api.github.com/repos/terraform-linters/tflint/releases",
        ),
    ),
)
