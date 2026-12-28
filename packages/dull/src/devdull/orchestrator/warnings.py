"""Publish warning-only tool results in standard JUnit testcase output."""

import os
import tempfile
import xml.etree.ElementTree as ET  # nosec B405: trusted local JUnit reports
from pathlib import Path


def write_warnings(destination: Path, name: str, detail: str, *, fresh: bool) -> None:
    """Move failure and error details to system-out, keeping existing skips."""
    if fresh:
        try:
            root = ET.parse(destination).getroot()  # nosec B314
        except ET.ParseError as exc:
            raise ValueError(f"Invalid JUnit report {destination}: {exc}") from exc
    else:
        root = ET.Element("testsuites")
        ET.SubElement(root, "testsuite", name=name)

    if root.tag not in ("testsuite", "testsuites"):
        raise ValueError(f"Invalid JUnit report: {destination}")

    converted = False
    for case in root.iter("testcase"):
        for child in list(case):
            if child.tag in ("failure", "error"):
                message = child.get("message", child.tag)
                _append_warning(case, f"{message}\n{child.text or ''}".rstrip())
                case.remove(child)
                converted = True

    if not converted:
        suite = next(root.iter("testsuite"), None)
        if suite is None:
            suite = ET.SubElement(root, "testsuite", name=name)
        _append_warning(ET.SubElement(suite, "testcase", name=name), detail)

    for suite in root.iter():
        if suite.tag in ("testsuite", "testsuites"):
            cases = list(suite.iter("testcase"))
            suite.set("tests", str(len(cases)))
            suite.set("failures", "0")
            suite.set("errors", "0")
            suite.set(
                "skipped", str(sum(case.find("skipped") is not None for case in cases))
            )

    _write_report(destination, root)


def _write_report(destination: Path, root: ET.Element) -> None:
    ET.indent(root)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=destination.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            ET.ElementTree(root).write(stream, encoding="utf-8", xml_declaration=True)
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _append_warning(case: ET.Element, message: str) -> None:
    output = case.find("system-out")
    if output is None:
        output = ET.SubElement(case, "system-out")
    message = "".join(
        (
            character
            if character in "\t\n\r"
            or 0x20 <= ord(character) <= 0xD7FF
            or 0xE000 <= ord(character) <= 0xFFFD
            or 0x10000 <= ord(character) <= 0x10FFFF
            else "\ufffd"
        )
        for character in message
    )
    output.text = (
        f"{output.text}\n\nWARNING: {message}" if output.text else f"WARNING: {message}"
    )
