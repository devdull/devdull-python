"""Render a JUnit case per file, retaining the complete raw JSON diagnostics."""

from collections import defaultdict
import json
from pathlib import Path
import re
from typing import Any
import xml.etree.ElementTree as ET

from dullcheck.wuff.constants import (
    COMMAND_NAME, DIAGNOSTIC_CODE, DIAGNOSTIC_FILENAME, DIAGNOSTIC_LOCATION,
    DIAGNOSTIC_MESSAGE, LOCATION_COLUMN, LOCATION_ROW, RUFF_EXECUTABLE, TEXT_ENCODING,
)
from dullcheck.wuff.runner import Scan

JUNIT_ROOT = "testsuites"
JUNIT_SUITE = "testsuite"
JUNIT_CASE = "testcase"
JUNIT_FAILURE = "failure"
JUNIT_ERROR = "error"
JUNIT_SKIPPED = "skipped"
VIOLATION_TYPE = "RuffViolation"
TOOL_ERROR_TYPE = "WuffError"
TOOL_ERROR_CASE_NAME = "Ruff tooling"
SYNTAX_DIAGNOSTIC_LABEL = "syntax"
INCOMPLETE_SCAN_MESSAGE = "Scan incomplete due to a tooling error"
INVALID_XML_CHARACTERS = re.compile(
    r"[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]"
)


def _xml_text(value: str) -> str:
    # XML 1.0 cannot represent these characters. Raw diagnostics remain lossless
    # in JSON below, where control characters are represented by escape sequences.
    return INVALID_XML_CHARACTERS.sub("\ufffd", value)


def write_report(output: Path, result: Scan, error: str | None = None) -> None:
    grouped = group_diagnostics(result.diagnostics)
    files = sorted(set(result.files) | set(grouped))
    root = ET.Element(JUNIT_ROOT)
    suite = ET.SubElement(root, JUNIT_SUITE, name=RUFF_EXECUTABLE)
    for filename in files:
        suite.append(_file_case(filename, grouped[filename], incomplete=bool(error)))
    if error:
        case = ET.SubElement(suite, JUNIT_CASE, name=TOOL_ERROR_CASE_NAME, classname=COMMAND_NAME)
        ET.SubElement(case, JUNIT_ERROR, type=TOOL_ERROR_TYPE, message=_xml_text(error)).text = _xml_text(error)
    counts = {
        "tests": str(len(suite)),
        "failures": str(len(suite.findall(f"{JUNIT_CASE}/{JUNIT_FAILURE}"))),
        "errors": str(len(suite.findall(f"{JUNIT_CASE}/{JUNIT_ERROR}"))),
        "skipped": str(len(suite.findall(f"{JUNIT_CASE}/{JUNIT_SKIPPED}"))),
    }
    root.attrib.update(counts)
    suite.attrib.update(counts)
    ET.indent(root)
    output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(output, encoding=TEXT_ENCODING, xml_declaration=True)


def group_diagnostics(diagnostics: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Use the same file identities for terminal and JUnit results."""
    grouped = defaultdict(list)
    for diagnostic in diagnostics:
        grouped[str(Path(diagnostic[DIAGNOSTIC_FILENAME]).resolve())].append(diagnostic)
    return grouped


def format_diagnostic(diagnostic: dict[str, Any]) -> str:
    """Preserve Ruff's code, message and starting location in readable output."""
    location = diagnostic[DIAGNOSTIC_LOCATION]
    return (
        f"{diagnostic.get(DIAGNOSTIC_CODE) or SYNTAX_DIAGNOSTIC_LABEL}: {diagnostic[DIAGNOSTIC_MESSAGE]} "
        f"({location[LOCATION_ROW]}:{location[LOCATION_COLUMN]})"
    )


def _file_case(filename: str, violations: list[dict[str, Any]], incomplete: bool) -> ET.Element:
    """Translate one file without coupling its outcome to suite bookkeeping."""
    try:
        display = Path(filename).relative_to(Path.cwd()).as_posix()
    except ValueError:
        display = Path(filename).as_posix()
    case = ET.Element(JUNIT_CASE, name=_xml_text(display), classname=RUFF_EXECUTABLE, file=_xml_text(display))
    if violations:
        lines = [format_diagnostic(d) for d in violations]
        failure = ET.SubElement(case, JUNIT_FAILURE, type=VIOLATION_TYPE, message=_xml_text("\n".join(lines)))
        failure.text = json.dumps(violations, ensure_ascii=True, indent=2)
    elif incomplete:
        ET.SubElement(case, JUNIT_SKIPPED, message=INCOMPLETE_SCAN_MESSAGE)
    return case
