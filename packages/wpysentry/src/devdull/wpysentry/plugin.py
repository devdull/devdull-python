"""Advertise wpysentry without importing its CLI or running its linter."""

from devdull.common.tools import Tool

tool = Tool(
    name="wpysentry",
    description="Python dependency audits with PySentry",
    entry_point="devdull.wpysentry.cli:main",
    required_distributions=("pysentry-rs",),
    required_executables=("pysentry-rs",),
    report_filename="TEST-wpysentry.xml",
    supports_version=True,
    supports_pre_commit=True,
    pre_commit_suffixes=(
        "pyproject.toml",
        "uv.lock",
        "poetry.lock",
        "pipfile",
        "pipfile.lock",
        "pip.lock",
        "requirements.txt",
    ),
)
