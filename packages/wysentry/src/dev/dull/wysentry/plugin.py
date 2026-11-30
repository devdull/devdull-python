"""Advertise wysentry without importing its CLI or running its linter."""

from dev.dull.common.tools import Tool

tool = Tool(
    name="wysentry",
    description="Python dependency audits with PySentry",
    entry_point="dev.dull.wysentry.cli:main",
    required_distributions=("pysentry-rs",),
    required_executables=("pysentry-rs",),
    report_filename="TEST-wysentry.xml",
)
