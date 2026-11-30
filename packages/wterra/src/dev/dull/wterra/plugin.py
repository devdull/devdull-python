"""Register Terraform checks without loading either external tool."""

from dev.dull.common import Tool

tool = Tool(
    name="wterra",
    description="Terraform formatting and TFLint checks",
    entry_point="dev.dull.wterra.cli:main",
    required_executables=("terraform", "tflint"),
    report_filename="TEST-wterra.xml",
)
