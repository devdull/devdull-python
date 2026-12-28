"""Capture the file inventory from the native Codespell 2.4 scan."""

import json
import os
import re
import sys
from configparser import Error as ConfigError
from contextlib import redirect_stderr, redirect_stdout
from fnmatch import fnmatchcase
from io import StringIO
from pathlib import Path
from typing import Any
from unittest.mock import patch

from codespell_lib import _codespell as codespell
from devdull.common.discovery import is_generated_directory

_native_parse = codespell.parse_file
_native_open = codespell.FileOpener.open
_native_walk = os.walk
SourceFragments = list[tuple[bool, int, list[str]]]


class Audit:
    """Observe the native text opener and collect diagnostics per source."""

    def __init__(self) -> None:
        self.files: set[str] = set()
        self.completed_files: set[str] = set()
        self.diagnostics: list[dict[str, Any]] = []
        self.warnings: list[dict[str, Any]] = []
        self.fragments: SourceFragments = []

    def open_text(
        self, opener: codespell.FileOpener, filename: str
    ) -> tuple[SourceFragments, str]:
        """Record files at the point Codespell tries to decode their text."""
        self.files.add(str(Path(filename).resolve()))
        try:
            self.fragments, encoding = _native_open(opener, filename)
        except OSError as exc:
            raise ValueError(f"Codespell could not read {filename}: {exc}") from exc
        return self.fragments, encoding

    def parse_file(self, filename: str, *args: Any, **kwargs: Any) -> int:
        """Keep native selection, deduplicate inputs, and associate native warnings."""
        path = Path(filename)
        resolved = str(path.resolve())
        if resolved in self.files or any(
            fnmatchcase(name, "TEST-*.xml") for name in (path.name, Path(resolved).name)
        ):
            return 0

        self.fragments = []
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            count = _native_parse(filename, *args, **kwargs)

        warning = stderr.getvalue().rstrip()
        if warning:
            if resolved not in self.files:
                self.files.add(resolved)
                raise ValueError(f"Codespell could not scan {filename}: {warning}")
            self.warnings.append(
                {
                    "filename": resolved,
                    "code": "codespell-warning",
                    "message": warning,
                    "location": {"row": 1, "column": 1},
                    "severity": "warning",
                }
            )
        if count:
            self._collect_findings(filename, resolved, stdout.getvalue(), count)
        if resolved in self.files:
            self.completed_files.add(resolved)
        return count

    def _collect_findings(
        self, filename: str, resolved: str, output: str, count: int
    ) -> None:
        native_results = re.sub(
            r"^" + re.escape(filename) + ":", "", output, flags=re.MULTILINE
        )
        matches = [
            re.fullmatch(r"(\d+): (.+)", line) for line in native_results.splitlines()
        ]
        if len(matches) != count or any(match is None for match in matches):
            raise ValueError(f"Unrecognized Codespell diagnostics for {filename}.")
        source = {
            offset + index: text.rstrip("\r\n")
            for ignored, offset, fragment in self.fragments
            if not ignored
            for index, text in enumerate(fragment, start=1)
        }
        for match in matches:
            if match is None:
                raise ValueError(f"Unrecognized Codespell diagnostic for {filename}.")
            row = int(match[1])
            self.diagnostics.append(
                _diagnostic(resolved, row, match[2], source.get(row, ""))
            )

    def write(self, destination: Path) -> None:
        """Preserve the inventory and any completed diagnostics on failure."""
        report = {
            "files": sorted(self.files),
            "completed_files": sorted(self.completed_files),
            "diagnostics": self.diagnostics,
            "warnings": self.warnings,
        }
        destination.write_text(json.dumps(report), encoding="utf-8")


def _diagnostic(filename: str, row: int, message: str, source: str) -> dict[str, Any]:
    word, _, _ = message.partition(" ==> ")
    # Native output has no column. Only underline an unambiguous occurrence.
    occurrences = list(re.finditer(re.escape(word), source)) if word else []
    column = occurrences[0].start() + 1 if len(occurrences) == 1 else None
    return {
        "filename": filename,
        "code": "spelling",
        "message": message,
        "location": {"row": row, "column": column},
        "source": source,
        "word": word,
    }


def _raise_walk_error(error: OSError) -> None:
    raise error


def _walk(*args: Any, **kwargs: Any) -> Any:
    for directory, children, files in _native_walk(
        *args, **{**kwargs, "onerror": _raise_walk_error}
    ):
        children[:] = [
            name
            for name in children
            if not is_generated_directory(Path(directory) / name)
        ]
        yield directory, children, files


def main() -> int:
    """Run the native scanner once with the validated configuration."""
    output, *arguments = sys.argv[1:]
    audit = Audit()

    def open_text(
        opener: codespell.FileOpener, filename: str
    ) -> tuple[SourceFragments, str]:
        return audit.open_text(opener, filename)

    try:
        parsed = codespell.parse_options(arguments)
        options, _, _ = parsed
        if options.write_changes or options.interactive:
            raise ValueError(
                "codespell write-changes and interactive modes are not supported."
            )
        if (
            options.check_filenames
            or options.summary
            or options.count
            or any(
                value is not None
                for value in (
                    options.context,
                    options.before_context,
                    options.after_context,
                )
            )
        ):
            raise ValueError(
                "codespell filename checks, summaries, counts and context are "
                "not supported."
            )
        options.colors = False
        options.quiet_level |= (
            codespell.QuietLevels.BINARY_FILE | codespell.QuietLevels.CONFIG_FILES
        )
        with (
            patch.object(codespell, "parse_options", return_value=parsed),
            patch.object(codespell, "parse_file", audit.parse_file),
            patch.object(codespell.FileOpener, "open", open_text),
            patch.object(os, "walk", _walk),
        ):
            return codespell.main(*arguments)
    except (OSError, ValueError, ConfigError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    finally:
        audit.write(Path(output))


if __name__ == "__main__":
    raise SystemExit(main())
