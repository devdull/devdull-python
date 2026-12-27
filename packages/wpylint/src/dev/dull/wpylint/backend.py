"""Run Pylint's native discovery and serialize every file it visits."""

import json
import os
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from pylint.lint import PyLinter, Run
from pylint.reporters.json_reporter import JSON2Reporter
from pylint.reporters.ureports.nodes import Section

from dev.dull.wpylint.runner import PYLINT_EXCLUDED_PATH_ENV


class AuditLinter(PyLinter):
    """Keep Pylint discovery and policy while owning the output format."""

    def _load_reporters(self, reporter_names: str) -> None:
        """Reserve the output stream and destination for the audit reporter."""

    def check(self, files_or_modules: Sequence[str]) -> None:
        """Keep project exclusions and skip hidden and generated paths."""
        excluded_path = os.environ[PYLINT_EXCLUDED_PATH_ENV]
        self.config.ignore_paths = [
            *self.config.ignore_paths,
            *(
                re.compile(re.escape(str(Path(path))) + r"[/\\]" + excluded_path)
                for path in files_or_modules
                if Path(path).is_dir()
            ),
        ]
        self.config.from_stdin = False
        super().check(files_or_modules)


class AuditRun(Run):  # pylint: disable=too-few-public-methods
    """Use the project Pylint configuration with audit-specific output."""

    LinterClass = AuditLinter


class AuditReporter(JSON2Reporter):
    """Track real Pylint inputs, including files that emit no messages."""

    def __init__(self) -> None:
        super().__init__()
        self.files: set[str] = set()

    def on_set_current_module(self, module: str, filepath: str | None) -> None:
        """Record paths that Pylint actually opens for analysis."""
        if filepath and Path(filepath).is_file():
            self.files.add(str(Path(filepath).resolve()))

    def display_messages(self, layout: Section | None) -> None:
        """Leave JSON output to the audit writer, including on scan errors."""

    def write(self, destination: Path) -> None:
        """Write original message records and rule descriptions for the wrapper."""
        descriptions = {
            code: self.linter.msgs_store.get_message_definitions(code)[0].description
            for code in {message.msg_id for message in self.messages}
        }
        report = {
            "files": sorted(self.files),
            "messages": [self.serialize(message) for message in self.messages],
            "descriptions": descriptions,
        }
        destination.write_text(json.dumps(report), encoding="utf-8")


def main() -> int:
    """Return Pylint's native status and keep its inventory on usage errors."""
    destination, *arguments = sys.argv[1:]
    reporter = AuditReporter()
    try:
        return AuditRun(arguments, reporter=reporter, exit=False).linter.msg_status
    finally:
        reporter.write(Path(destination))


if __name__ == "__main__":
    raise SystemExit(main())
