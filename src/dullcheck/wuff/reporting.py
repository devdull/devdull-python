"""Render a JUnit case per file, retaining the complete raw JSON diagnostics."""

import json
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Any

from dullcheck.wuff.constants import (
    COMMAND_NAME,
    DIAGNOSTIC_CODE,
    DIAGNOSTIC_FILENAME,
    DIAGNOSTIC_LOCATION,
    DIAGNOSTIC_MESSAGE,
    INCOMPLETE_SCAN_MESSAGE,
    INVALID_XML_CHARACTERS,
    JUNIT_CASE,
    JUNIT_ERROR,
    JUNIT_FAILURE,
    JUNIT_ROOT,
    JUNIT_SKIPPED,
    JUNIT_SUITE,
    LOCATION_COLUMN,
    LOCATION_ROW,
    RUFF_EXECUTABLE,
    SYNTAX_DIAGNOSTIC_LABEL,
    TEXT_ENCODING,
    TOOL_ERROR_CASE_NAME,
    TOOL_ERROR_TYPE,
    VIOLATION_TYPE,
)
from dullcheck.wuff.runner import Scan


def _xml_text(value: str) -> str:
    # XML 1.0 cannot represent these characters. Raw diagnostics remain lossless
    # in JSON below, where control characters are represented by escape sequences.
    return INVALID_XML_CHARACTERS.sub("\ufffd", value)


def write_report(output: Path, result: Scan, error: str | None = None) -> None:
    """Write per-file JUnit results, including incomplete scans and tool errors."""
    grouped = group_diagnostics(result.diagnostics)
    files = sorted(set(result.files) | set(grouped))
    root = ET.Element(JUNIT_ROOT)
    suite = ET.SubElement(root, JUNIT_SUITE, name=RUFF_EXECUTABLE)
    for filename in files:
        suite.append(_file_case(filename, grouped[filename], incomplete=bool(error)))
    if error:
        case = ET.SubElement(
            suite, JUNIT_CASE, name=TOOL_ERROR_CASE_NAME, classname=COMMAND_NAME
        )
        ET.SubElement(
            case, JUNIT_ERROR, type=TOOL_ERROR_TYPE, message=_xml_text(error)
        ).text = _xml_text(error)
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


def group_diagnostics(
    diagnostics: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Use the same file identities for terminal and JUnit results."""
    grouped = defaultdict(list)
    for diagnostic in diagnostics:
        grouped[str(Path(diagnostic[DIAGNOSTIC_FILENAME]).resolve())].append(diagnostic)
    return grouped


def format_diagnostic(diagnostic: dict[str, Any]) -> str:
    """Preserve Ruff's code, message and starting location in readable output."""
    location = diagnostic[DIAGNOSTIC_LOCATION]
    return (
        f"{diagnostic.get(DIAGNOSTIC_CODE) or SYNTAX_DIAGNOSTIC_LABEL}: "
        f"{diagnostic[DIAGNOSTIC_MESSAGE]} "
        f"({location[LOCATION_ROW]}:{location[LOCATION_COLUMN]})"
    )


def _file_case(
    filename: str, violations: list[dict[str, Any]], incomplete: bool
) -> ET.Element:
    """Translate one file without coupling its outcome to suite bookkeeping."""
    try:
        display = Path(filename).relative_to(Path.cwd()).as_posix()
    except ValueError:
        display = Path(filename).as_posix()
    case = ET.Element(
        JUNIT_CASE,
        name=_xml_text(display),
        classname=RUFF_EXECUTABLE,
        file=_xml_text(display),
    )
    if violations:
        lines = [format_diagnostic(d) for d in violations]
        failure = ET.SubElement(
            case,
            JUNIT_FAILURE,
            type=VIOLATION_TYPE,
            message=_xml_text("\n".join(lines)),
        )
        failure.text = json.dumps(violations, ensure_ascii=True, indent=2)
    elif incomplete:
        ET.SubElement(case, JUNIT_SKIPPED, message=INCOMPLETE_SCAN_MESSAGE)
    return case
