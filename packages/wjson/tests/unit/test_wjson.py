"""Validate JSON auditing policies, precise locations and read-only reports."""

import json
import xml.etree.ElementTree as ET

import pytest
from dev.dull.pytest import FileScanResult
from dev.dull.wjson.cli import main
from dev.dull.wjson.discovery import discover
from dev.dull.wjson.runner import scan

pytestmark = pytest.mark.unit


def inspect(tmp_path, text, policy="warn"):
    path = tmp_path / "example.json"
    path.write_text(text, encoding="utf-8")
    result = FileScanResult()
    scan([str(path)], policy, result)
    return result


def test_duplicate_diagnostics_include_both_locations_and_correction_guidance(tmp_path):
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


def test_keys_are_scoped_to_objects_and_escaped_equivalents_are_duplicates(tmp_path):
    result = inspect(
        tmp_path,
        r'{"name": 1, "\u006eame": 2, "nested": {"name": 3}, "array": [{"name": 4}, {"name": 5}]}',
    )
    assert len(result.warnings) == 1
    assert result.warnings[0]["key"] == "name"


def test_repeated_keys_always_reference_first_definition_and_unicode_columns(tmp_path):
    result = inspect(tmp_path, '{"café": 1, "café": 2, "café": 3}')
    assert [item["location"]["column"] for item in result.warnings] == [13, 24]
    assert all(
        item["first_location"] == {"row": 1, "column": 2} for item in result.warnings
    )


def test_strings_do_not_confuse_structure_or_non_json_constant_checks(tmp_path):
    payload = {"literal": 'NaN Infinity -Infinity { } [ ] "x": "x":', "array": [1, 2]}
    result = inspect(tmp_path, json.dumps(payload))
    assert not result.warnings
    assert not result.diagnostics


def test_clean_nested_objects_need_no_source_location_pass(tmp_path, monkeypatch):
    def unexpected_token_pass(_source):
        pytest.fail("Clean JSON does not need a second token scan")

    monkeypatch.setattr("dev.dull.wjson.runner._inspect_tokens", unexpected_token_pass)
    result = inspect(tmp_path, r'[{"name": "NaN"}, {"\u006eame": "other"}]')
    assert not result.warnings
    assert not result.diagnostics


@pytest.mark.parametrize("source", ["null", "[true, false, null, 1e99999]", "9" * 5000])
def test_json_values_and_numeric_syntax_do_not_require_a_schema_or_range_limit(
    tmp_path, source
):
    result = inspect(tmp_path, source)
    assert not result.diagnostics
    assert not result.warnings


def test_syntax_errors_are_located_file_failures(tmp_path):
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


def test_all_non_json_constants_fail_even_when_duplicates_are_allowed(tmp_path):
    result = inspect(tmp_path, '[NaN, Infinity, -Infinity, "NaN"]', "allow")
    assert [item["code"] for item in result.diagnostics] == ["json-constant"] * 3
    assert [item["location"]["column"] for item in result.diagnostics] == [2, 7, 17]


@pytest.mark.parametrize(
    "arguments,exit_code,warning,failure",
    [
        ([], 0, True, False),
        (["--duplicate-keys", "allow"], 0, True, False),
        (["--duplicate-keys", "error"], 1, False, True),
        (["--fail-on-duplicate-keys"], 1, False, True),
    ],
)
def test_duplicate_modes_control_exit_status_and_junit_without_modification(
    tmp_path, monkeypatch, capsys, arguments, exit_code, warning, failure
):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "duplicate.json"
    source.write_text('{"x": 1, "x": 2}\n')
    original = source.read_bytes()
    assert main(arguments) == exit_code
    root = ET.parse("TEST-wjson.xml").getroot()
    assert root.get("tests") == "1"
    assert root.get("failures") == str(int(failure))
    assert root.get("errors") == "0"
    case = root.find(".//testcase")
    assert (case.find("failure") is not None) == failure
    assert (case.find("system-out") is not None) == warning
    if warning:
        assert "duplicate-key" in case.find("system-out").text
        assert '"first_location"' in case.find("system-out").text
        if "allow" in arguments:
            assert "enforcement skipped" in case.find("system-out").text
            assert '"check_status": "skipped"' in case.find("system-out").text
            assert root.get("skipped") == "0"  # JSON syntax was still validated.
    output = capsys.readouterr().out
    assert ("warnings summary" in output) == warning
    assert ("FAILURES" in output) == failure
    assert source.read_bytes() == original


def test_warnings_and_validation_errors_are_preserved_together(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "mixed.json").write_text('{"x": NaN, "x": 2}')
    assert main([]) == 1
    root = ET.parse("TEST-wjson.xml").getroot()
    case = root.find(".//testcase")
    assert root.get("tests") == "1"
    assert json.loads(case.find("failure").text)[0]["code"] == "json-constant"
    assert "duplicate-key" in case.find("system-out").text


def test_discovery_is_recursive_unique_and_avoids_virtual_environments(tmp_path):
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


def test_invalid_utf8_fails_but_utf8_bom_is_accepted(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "bad.json").write_bytes(b'{"name": "\xff"}')
    (tmp_path / "bom.json").write_bytes(b'\xef\xbb\xbf{"name": "ok"}')
    assert main([]) == 1
    root = ET.parse("TEST-wjson.xml").getroot()
    assert root.get("failures") == "1"
    assert root.find(".//testcase[@name='bom.json']/failure") is None
    assert (
        json.loads(root.find(".//testcase[@name='bad.json']/failure").text)[0]["code"]
        == "json-encoding"
    )


def test_read_error_is_a_tooling_error_with_inventory_retained(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "source.json").write_text("{}")

    def unreadable(path):
        raise PermissionError("Cannot read source.json")

    monkeypatch.setattr("dev.dull.wjson.runner._validate", unreadable)
    assert main([]) == 2
    root = ET.parse("TEST-wjson.xml").getroot()
    assert root.get("errors") == "1"
    assert root.get("skipped") == "1"
    assert "PASSED" not in capsys.readouterr().out


def test_decoder_capacity_failure_is_not_misreported_as_invalid_json(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "deep.json").write_text("{}")

    def too_deep(*args, **kwargs):
        raise RecursionError("capacity")

    monkeypatch.setattr("dev.dull.wjson.runner.json.loads", too_deep)
    assert main([]) == 2
    root = ET.parse("TEST-wjson.xml").getroot()
    assert root.get("failures") == "0"
    assert root.get("errors") == "1"


def test_empty_context_is_a_zero_test_scan_and_missing_path_is_error(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    assert main([]) == 0
    assert ET.parse("TEST-wjson.xml").getroot().get("tests") == "0"
    assert main(["missing.json"]) == 2
    assert ET.parse("TEST-wjson.xml").getroot().get("errors") == "1"


def test_report_destination_cannot_replace_json_source(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "source.json"
    source.write_text("{}")
    assert main(["-o", str(source)]) == 2
    assert source.read_text() == "{}"
    assert ET.parse("TEST-wjson.xml").getroot().get("errors") == "1"
