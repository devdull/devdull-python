# Add a custom checker to /dev/dull

A custom checker is a Python package that registers a `Tool` in the
`dev.dull.tools` entry-point group. Install it in the same Python environment
as `dull`. It then appears in `dull list` and can run independently or as part
of `dull run`.

The example below builds `wlineend`, a read-only check for a final newline in
nonempty UTF-8 `.txt` files in the working directory. It uses Python's standard
library as the backend.

## 1. Define the package and entry points

Create this layout in a directory of your choice.

```text
wlineend/
  pyproject.toml
  src/
    dev/
      dull/
        wlineend/
          __init__.py
          plugin.py
          cli.py
```

Leave `dev/` and `dev/dull/` without `__init__.py`; they are implicit namespace
packages. The concrete `dev/dull/wlineend` package contains an `__init__.py`.
Put this in it:

```python
from importlib.metadata import version

__version__ = version("dev.dull.wlineend")
```

Put the following in `wlineend/pyproject.toml`.

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "dev.dull.wlineend"
version = "0.1.0"
requires-python = ">=3.11,<3.15"
dependencies = ["dev.dull.common", "dev.dull.pytest"]

[project.scripts]
wlineend = "dev.dull.wlineend.cli:main"

[project.entry-points."dev.dull.tools"]
wlineend = "dev.dull.wlineend.plugin:tool"

[tool.setuptools.packages.find]
where = ["src"]
include = ["dev.dull.wlineend*"]
namespaces = true
```

Put the descriptor in `src/dev/dull/wlineend/plugin.py`. Loading it should be
side-effect free. The registration name and `Tool.name` must match and be
unique among installed checkers.

```python
from dev.dull.common import Tool

TOOL_NAME = "wlineend"
DEFAULT_REPORT = "TEST-wlineend.xml"

tool = Tool(
    name=TOOL_NAME,
    description="Check final newlines in UTF-8 text files",
    entry_point="dev.dull.wlineend.cli:main",
    report_filename=DEFAULT_REPORT,
    supports_version=True,
)
```

The controller calls `main([])` by default. With `--output-dir`, it passes
`["-o", "<absolute report path>"]`. Set `report_option` on the descriptor
if your command uses a different flag. Give each checker its own report
filename so several checkers can write to the same directory.

## 2. Implement the scan and reporting

Put this in `src/dev/dull/wlineend/cli.py`. The shared reporter prints every
discovered file, groups findings by file, and writes the corresponding JUnit
cases.

```python
import argparse
import platform
import sys
import time
from pathlib import Path

from dev.dull.common.pytest import PytestActivityLabels
from dev.dull.common.versions import print_version
from dev.dull.pytest import (
    FileScanResult,
    PytestJUnitReport,
    print_command_collection,
    print_pytest_start,
    print_pytest_summary,
    write_report_safely,
)
from dev.dull.wlineend import __version__

from dev.dull.wlineend import plugin


class LineendReport(PytestJUnitReport):
    COMMAND_NAME = plugin.TOOL_NAME
    TOOL_NAME = "lineend"

    @classmethod
    def activity_labels(cls):
        return PytestActivityLabels(
            "MissingFinalNewline", "LineendError", "lineend tooling"
        )


def scan(result: FileScanResult) -> None:
    with result.operation("discover", "List top-level, visible .txt files"):
        result.files.extend(
            sorted(
                str(path.resolve())
                for path in Path.cwd().glob("*.txt")
                if not path.name.startswith(".")
                and not path.is_symlink()
                and path.is_file()
            )
        )

    with result.operation("check", "Check UTF-8 text for a final newline"):
        for filename in result.files:
            try:
                text = Path(filename).read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                raise ValueError(f"{filename}: {exc}") from exc
            if text and not text.endswith("\n"):
                row = text.count("\n") + 1
                column = len(text.rsplit("\n", 1)[-1]) + 1
                result.diagnostics.append(
                    {
                        "filename": filename,
                        "code": "LINEEND001",
                        "message": "Add a newline at the end of the file",
                        "location": {"row": row, "column": column},
                    }
                )
            result.completed_files.add(filename)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check final newlines in text files.")
    parser.add_argument("-o", "--output", type=Path, default=Path(plugin.DEFAULT_REPORT))
    parser.add_argument("--version", action="store_true")
    args = parser.parse_args(argv)

    python_version = platform.python_version()
    if args.version:
        return print_version(plugin.TOOL_NAME, __version__, {"python": python_version})

    started = time.perf_counter()
    result = FileScanResult()
    error = None
    print_pytest_start(
        LineendReport, __version__, ["."], None, args.output,
        tool_version=f"stdlib (Python {python_version})",
    )
    try:
        scan(result)
    except (OSError, ValueError) as exc:
        error = str(exc)

    try:
        write_report_safely(LineendReport, args.output, result, error)
    except (OSError, ValueError) as exc:
        print(f"{plugin.TOOL_NAME}: cannot write report: {exc}", file=sys.stderr)
        return 2

    print_command_collection(result, LineendReport.TOOL_NAME)
    print_pytest_summary(
        LineendReport, result, args.output, time.perf_counter() - started, error
    )
    return 2 if error else int(bool(result.diagnostics))
```

Record files before checking them, including files with no findings. Add a
file to `completed_files` only after the check finishes. If a scan stops
partway through, the reporter marks pending files `SKIPPED` and adds a
separate JUnit error case. Preserve the backend's rule codes and source
locations in `diagnostics` and place non-failing messages in `warnings`.

Each standalone checker returns `0` for a clean scan, `1` for findings, or
`2` for a tooling or configuration error. Use the
[analysis tool validation template](ANALYSIS_TOOL_VALIDATION.md) to verify file
coverage, progress, error handling, and exit codes.

## 3. Install and verify

From the /dev/dull repository root, with the target virtual environment active:

```sh
python -m pip install ./packages/common ./packages/pytest ./packages/dull /path/to/wlineend
```

Run the following from an empty test directory. The sample has one passing file
and one finding. Both scan commands should exit `1`.

```sh
printf 'ready\n' > good.txt
printf 'missing newline' > bad.txt
dull list
dull --version
wlineend --version
wlineend
dull run wlineend --output-dir ./reports
```

Confirm that both files appear in the terminal and
`reports/TEST-wlineend.xml`. Add the missing newline and rerun for exit `0`.
Then add a `.txt` file containing invalid UTF-8 and rerun for exit `2`.

## Connecting a different backend

- For a Python dependency, list it in `[project].dependencies` and
  `required_distributions`. For a separately installed command, use
  `required_executables` so `dull list` can flag a missing backend on `PATH`.
  The [Wterraform descriptor](packages/wterraform/src/dev/dull/wterraform/plugin.py)
  declares two executables.
- For subprocess backends, use `CommandScanResult.run()` to capture the actual
  command and timing. Map the backend status to the wrapper's exit codes and
  use its discovery output or callbacks to identify clean files as well as
  failures.
- Report executable versions from the same `PATH` used for scanning. Use
  `print_package_version()` for Python package versions and
  `executable_version()` with `print_version()` for commands that support
  `--version`.
- `dull outdated` uses installed dependency metadata for Python packages. To
  enable release checks for an external tool, declare a `BackendSource` in
  `backend_sources`. Its name must match the key in your `--version` JSON.
  See the [controller guide](packages/dull/README.md) for source overrides and
  constraints.
