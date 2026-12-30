"""Advertise wcodespell without importing its CLI or running its linter."""

from devdull.common.tools import Tool

tool = Tool(
    name="wcodespell",
    description="Spelling checks with codespell",
    entry_point="devdull.wcodespell.cli:main",
    required_distributions=("codespell",),
    report_filename="TEST-wcodespell.xml",
    supports_version=True,
    supports_pre_commit=True,
    pre_commit_suffixes=(),
    pre_commit_excludes=(
        "packages/wcodespell/tests/integration/test_wcodespell.py",
        "packages/devdull-python/tests/integration/test_controller.py",
    ),
)
