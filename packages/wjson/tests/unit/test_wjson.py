"""Validate JSON auditing policies, precise locations and read-only reports."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Never

import pytest
from devdull.pytest import FileScanResult
from devdull.wjson.cli import main
from devdull.wjson.discovery import discover
from devdull.wjson.runner import scan

pytestmark = pytest.mark.unit


def inspect(tmp_path: Path, text: str, policy: str="warn") -> FileScanResult:
    """Inspect a JSON file with the given policy and return the scan result."""
    path = tmp_path / "example.json"
    path.write_text(text, encoding="utf-8")
    result = FileScanResult()
    scan([str(path)], policy, result)
    return result


def test_duplicate_diagnostics_include_both_locations_and_correction_guidance(
    tmp_path: Path
) -> None:
    """Test that duplicate keys produce warnings with both locations and correction
    guidance."""
    source = (
        '{\n  "enabled": true,\n  "enabled": false,\n  "nested": {"x": 1, "x": 2}\n}\n'
    )
    result = inspect(tmp_path, source)
    assert not result.diagnostics
    assert len(result.warnings) == 2
    warning = result.warnings[0]
    assert warning["key"] == "enabled"
    assert warning["first_location"] == {"row": 2, "column": 3}
    assert warning["location"] == {"row": 3, "column": 3}
    assert warning["severity"] == "warning"
    assert "Remove or rename" in warning["message"]
    assert (tmp_path / "example.json").read_text() == source


def test_keys_are_scoped_to_objects_and_escaped_equivalents_are_duplicates(
    tmp_path: Path
) -> None:
    """Test keys are scoped to objects and escaped equivalents are duplicates."""
    result = inspect(
        tmp_path,
        r'{"name": 1, "\u006eame": 2, "nested": {"name": 3}, '
        r'"array": [{"name": 4}, {"name": 5}]}',
    )
    assert len(result.warnings) == 1
    assert result.warnings[0]["key"] == "name"


def test_repeated_keys_always_reference_first_definition_and_unicode_columns(
    tmp_path: Path
) -> None:
    """Test that repeated keys always reference the first definition and handle unicode
    columns correctly."""
    result = inspect(tmp_path, '{"café": 1, "café": 2, "café": 3}')
    assert [item["location"]["column"] for item in result.warnings] == [13, 24]
    assert all(
        item["first_location"] == {"row": 1, "column": 2} for item in result.warnings
    )


def test_strings_do_not_confuse_structure_or_non_json_constant_checks(
    tmp_path: Path,
) -> None:
    """Test that strings containing JSON-like content or non-JSON constants do not
    trigger warnings or diagnostics."""
    payload = {"literal": 'NaN Infinity -Infinity { } [ ] "x": "x":', "array": [1, 2]}
    result = inspect(tmp_path, json.dumps(payload))
    assert not result.warnings
    assert not result.diagnostics


def test_clean_nested_objects_need_no_source_location_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that clean nested objects do not require a second token scan."""

    def unexpected_token_pass(_source: object) -> Never:
        """Implement the unexpected token pass helper."""
        pytest.fail("Clean JSON does not need a second token scan")

    monkeypatch.setattr("devdull.wjson.runner._inspect_tokens", unexpected_token_pass)
    result = inspect(tmp_path, r'[{"name": "NaN"}, {"\u006eame": "other"}]')
    assert not result.warnings
    assert not result.diagnostics


@pytest.mark.parametrize("source", ["null", "[true, false, null, 1e99999]", "9" * 5000])
def test_json_values_and_numeric_syntax_do_not_require_a_schema_or_range_limit(
    tmp_path: Path, source: str
) -> None:
    """Test json values and numeric syntax do not require a schema or range limit."""
    result = inspect(tmp_path, source)
    assert not result.diagnostics
    assert not result.warnings


def test_syntax_errors_are_located_file_failures(tmp_path: Path) -> None:
    """Test that syntax errors are correctly located and reported as file failures."""
    text = '{\n  "a": 1,\n}\n'
    result = inspect(tmp_path, text)
    assert len(result.diagnostics) == 1
    assert result.diagnostics[0]["code"] == "json-syntax"
    with pytest.raises(json.JSONDecodeError) as expected:
        json.loads(text)
    assert result.diagnostics[0]["location"] == {
        "row": expected.value.lineno,
        "column": expected.value.colno,
    }
    assert not result.warnings


def test_all_non_json_constants_fail_even_when_duplicates_are_allowed(
    tmp_path: Path,
) -> None:
    """Test that all non-JSON constants fail even when duplicate keys are allowed."""
    result = inspect(tmp_path, '[NaN, Infinity, -Infinity, "NaN"]', "allow")
    assert [item["code"] for item in result.diagnostics] == ["json-constant"] * 3
    assert [item["location"]["column"] for item in result.diagnostics] == [2, 7, 17]


@pytest.mark.parametrize(
    "arguments,exit_code",
    [
        ([], 0),
        (["--duplicate-keys", "allow"], 0),
        (["--duplicate-keys", "error"], 1),
        (["--fail-on-duplicate-keys"], 1),
    ],
)
def test_duplicate_modes_control_exit_status_and_junit_without_modification(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
    exit_code: int,
) -> None:
    """Test that different duplicate key modes control exit status and JUnit output
    correctly."""
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "duplicate.json"
    source.write_text('{"x": 1, "x": 2}\n')
    original = source.read_bytes()
    assert main(arguments) == exit_code
    root = ET.parse("TEST-wjson.xml").getroot()
    assert root.get("tests") == "1"
    failed = exit_code == 1
    assert root.get("failures") == str(exit_code)
    assert root.get("errors") == "0"
    case = root.find(".//testcase")
    assert case is not None
    assert (case.find("failure") is not None) == failed
    assert (case.find("system-out") is not None) == (not failed)
    if not failed:
        warnings = case.findtext("system-out", "")
        assert "duplicate-key" in warnings
        assert '"first_location"' in warnings
        if "allow" in arguments:
            assert "enforcement skipped" in warnings
            assert '"check_status": "skipped"' in warnings
            assert root.get("skipped") == "0"  # JSON syntax was still validated.
    output = capsys.readouterr().out
    assert ("warnings summary" in output) == (not failed)
    assert ("FAILURES" in output) == failed
    assert source.read_bytes() == original


def test_warnings_and_validation_errors_are_preserved_together(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that warnings and validation errors are preserved together in the output."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "mixed.json").write_text('{"x": NaN, "x": 2}')
    assert main([]) == 1
    root = ET.parse("TEST-wjson.xml").getroot()
    case = root.find(".//testcase")
    assert root.get("tests") == "1"
    assert case is not None
    assert json.loads(case.findtext("failure", ""))[0]["code"] == "json-constant"
    assert "duplicate-key" in case.findtext("system-out", "")


def test_discovery_is_recursive_unique_and_avoids_virtual_environments(
    tmp_path: Path
) -> None:
    """Test that JSON discovery is recursive, unique, and avoids virtual
    environments."""
    (tmp_path / "top.JSON").write_text("{}")
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "settings.json").write_text("{}")
    (nested / "not-json.txt").write_text("{}")
    for name in (".git", ".terraform", "custom-environment"):
        directory = tmp_path / name
        directory.mkdir()
        (directory / "ignored.json").write_text("{}")
        if name == "custom-environment":
            (directory / "pyvenv.cfg").write_text("home = python")
    assert discover([str(tmp_path), str(tmp_path / "top.JSON")]) == sorted(
        [tmp_path / "top.JSON", nested / "settings.json"]
    )


def test_invalid_utf8_fails_but_utf8_bom_is_accepted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that invalid UTF-8 fails but UTF-8 BOM is accepted."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "bad.json").write_bytes(b'{"name": "\xff"}')
    (tmp_path / "bom.json").write_bytes(b'\xef\xbb\xbf{"name": "ok"}')
    assert main([]) == 1
    root = ET.parse("TEST-wjson.xml").getroot()
    assert root.get("failures") == "1"
    assert root.find(".//testcase[@name='bom.json']/failure") is None
    failure = root.findtext(".//testcase[@name='bad.json']/failure", "")
    assert json.loads(failure)[0]["code"] == "json-encoding"


def test_read_error_is_a_tooling_error_with_inventory_retained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test that a read error is treated as a tooling error while retaining inventory
    information."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "source.json").write_text("{}")

    def unreadable(path: Path) -> Never:
        """Implement the unreadable helper."""
        raise PermissionError("Cannot read source.json")

    monkeypatch.setattr("devdull.wjson.runner._validate", unreadable)
    assert main([]) == 2
    root = ET.parse("TEST-wjson.xml").getroot()
    assert root.get("errors") == "1"
    assert root.get("skipped") == "1"
    assert "PASSED" not in capsys.readouterr().out


def test_decoder_capacity_failure_is_not_misreported_as_invalid_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that a JSON decoder capacity failure is treated as a tooling error and not
    misreported as invalid JSON."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "deep.json").write_text("{}")

    def too_deep(*args: object, **kwargs: object) -> Never:
        """Implement the too deep helper."""
        raise RecursionError("capacity")

    monkeypatch.setattr("devdull.wjson.runner.json.loads", too_deep)
    assert main([]) == 2
    root = ET.parse("TEST-wjson.xml").getroot()
    assert root.get("failures") == "0"
    assert root.get("errors") == "1"


def test_empty_context_is_a_zero_test_scan_and_missing_path_is_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test empty contexts and missing paths."""
    monkeypatch.chdir(tmp_path)
    assert main([]) == 0
    assert ET.parse("TEST-wjson.xml").getroot().get("tests") == "0"
    assert main(["missing.json"]) == 2
    assert ET.parse("TEST-wjson.xml").getroot().get("errors") == "1"


def test_report_destination_cannot_replace_json_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test report destination cannot replace json source."""
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "source.json"
    source.write_text("{}")
    assert main(["-o", str(source)]) == 2
    assert source.read_text() == "{}"
    assert ET.parse("TEST-wjson.xml").getroot().get("errors") == "1"
