"""Register Terraform checks without loading either external tool."""

from devdull.common import Tool
from devdull.common.tools import BackendSource

tool = Tool(
    name="wterraform",
    description="Terraform formatting and TFLint checks",
    entry_point="devdull.wterraform.cli:main",
    required_executables=("terraform", "tflint"),
    report_filename="TEST-wterraform.xml",
    supports_version=True,
    supports_pre_commit=True,
    pre_commit_suffixes=(".tf", ".tfvars", ".tfvar", ".tf.json", ".tfvars.json"),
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
