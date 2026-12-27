"""Advertise wpysentry without importing its CLI or running its linter."""

from dev.dull.common.tools import Tool

tool = Tool(
    name="wpysentry",
    description="Python dependency audits with PySentry",
    entry_point="dev.dull.wpysentry.cli:main",
    required_distributions=("pysentry-rs",),
    required_executables=("pysentry-rs",),
    report_filename="TEST-wpysentry.xml",
    supports_version=True,
)
