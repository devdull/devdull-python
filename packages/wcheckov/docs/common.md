<!-- pyml disable-next-line MD033,MD041 -->
<img src="images/dullcheck-app-mark-large.png" alt="/dev/dull icon" width="80">

# /dev/dull · Common

`devdull.common` provides shared identity and diagnostic contracts for the
[/dev/dull workspace](../../../README.md). This package lets tools and report
writers agree on diagnostic fields and tool-specific labels.

It provides:

- Namespace identity (`ROOT_NAMESPACE`, `HUMAN_READABLE_NAME`) and UTF-8 encoding.
- Diagnostic field names for filenames, codes, messages and source locations.
- `PytestActivity`, the abstract reporting activity contract.
- `PytestActivityLabels`, the failure and tooling-error labels supplied by a tool.
- `Tool` and `TOOL_ENTRY_POINT_GROUP`, the optional controller's registration contract.
- Shared discovery, precommit path selection, line-length defaults, subprocess
  error formatting, warning records, and generated-path exclusions.

The [reporting package](../../devdull-pytest/README.md) uses these contracts;
[Wruff](../../wruff/README.md) supplies the concrete Ruff-specific labels.

## Use

```python
from devdull.common import DIAGNOSTIC_FILENAME, PytestActivityLabels

labels = PytestActivityLabels(
    violation_type="ExampleViolation",
    tool_error_type="ExampleError",
    tool_error_case_name="Example tooling",
)
```

Custom wrappers declare `supports_pre_commit`, `pre_commit_suffixes`, optional
`pre_commit_excludes`, and `supports_line_length` on `Tool`. The controller
passes the shared `--pre-commit` and `--line-length` options only to wrappers
that advertise those capabilities.

Requires Python 3.11–3.14. Install and develop it through the
[workspace setup](../../../README.md#workspace-setup).

[MIT License](../../../LICENSE)

For tool registration and default execution, see the
[controller guide](../../devdull-python/README.md). This contract is separate from the JUnit
reporting activity contract, and does not require installing the controller.
