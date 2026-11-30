"""Exercise each public wrapper's CLI/JUnit boundary with controlled scan results."""

import json
import xml.etree.ElementTree as ET
from importlib import import_module

import pytest

pytestmark = pytest.mark.integration
WRAPPERS = (
    "wuff",
    "wamllnt",
    "wandit",
    "wymarkdownlnt",
    "wcodespell",
    "wysentry",
    "wterra",
    "wson",
)
BACKENDS = {
    "wuff": "ruff",
    "wamllnt": "yamllint",
    "wandit": "bandit",
    "wymarkdownlnt": "pymarkdownlnt",
    "wcodespell": "codespell",
    "wysentry": "pysentry-rs",
    "wterra": "terraform + tflint",
    "wson": "json",
}


@pytest.mark.parametrize("wrapper", WRAPPERS)
@pytest.mark.parametrize(
    "outcome,expected",
    [
        ("clean", {"tests": "2", "failures": "0", "errors": "0", "skipped": "0"}),
        ("findings", {"tests": "2", "failures": "1", "errors": "0", "skipped": "0"}),
        ("incomplete", {"tests": "3", "failures": "0", "errors": "1", "skipped": "2"}),
        ("mixed", {"tests": "3", "failures": "1", "errors": "1", "skipped": "1"}),
    ],
)
def test_all_wrapper_cli_and_junit_outcomes_agree(
    tmp_path, monkeypatch, capsys, wrapper, outcome, expected
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NO_COLOR", "1")
    module = import_module(f"dev.dull.{wrapper}.cli")
    if wrapper == "wuff":
        monkeypatch.setattr("dev.dull.wuff.session.ruff_version", lambda: "ruff test")
    if wrapper == "wterra":
        monkeypatch.setattr(
            module, "tool_versions", lambda: "Terraform test + TFLint test"
        )
    good, bad = str(tmp_path / "good"), str(tmp_path / "bad")

    def controlled_scan(_paths, _options, result, *_extra):
        result.files.extend([good, bad, good])
        if outcome in {"findings", "mixed"}:
            result.diagnostics.extend(
                [
                    {
                        "filename": bad,
                        "code": "TEST1",
                        "message": "first finding",
                        "location": {"row": 1, "column": 1},
                    },
                    {
                        "filename": bad,
                        "code": "TEST2",
                        "message": "second finding",
                        "location": {"row": 2, "column": 3},
                    },
                ]
            )
        if outcome in {"incomplete", "mixed"}:
            raise OSError("Scan could not complete")

    monkeypatch.setattr(module, "scan", controlled_scan)
    output = tmp_path / f"TEST-{wrapper}.xml"
    expected_status = 2 if expected["errors"] == "1" else int(expected["failures"])
    assert module.main(["-o", str(output)]) == expected_status
    captured = capsys.readouterr()
    assert "session starts" in captured.out
    assert "generated JUnit XML file:" in captured.out
    root = ET.parse(output).getroot()
    assert root.attrib == expected
    (suite,) = root.findall("testsuite")
    assert all(suite.get(key) == count for key, count in expected.items())
    cases = suite.findall("testcase")
    assert len(cases) == int(expected["tests"])
    assert len({case.get("name") for case in cases}) == len(cases)
    for tag, count in (
        ("failure", "failures"),
        ("error", "errors"),
        ("skipped", "skipped"),
    ):
        assert len(root.findall(f".//testcase/{tag}")) == int(expected[count])
    if expected["failures"] == "1":
        case = root.find(".//testcase[@name='bad']")
        assert len(case.findall("failure")) == 1
        assert case.find("skipped") is None
        assert [item["code"] for item in json.loads(case.find("failure").text)] == [
            "TEST1",
            "TEST2",
        ]
        assert f"{bad} FAILED" in captured.out
        assert "FAILURES" in captured.out
        assert f"short test summary info [{BACKENDS[wrapper]}]" in captured.out
        assert "TEST1: first finding" in captured.out
        assert "TEST2: second finding" in captured.out
    if expected["errors"] == "1":
        assert "ERRORS" in captured.out
        assert "PASSED" not in captured.out
        assert "Scan could not complete" in captured.err
        assert "Scan could not complete" in root.find(".//error").text
        assert root.find(".//testcase[@name='good']/skipped") is not None
        assert f"{good} SKIPPED" in captured.out
    else:
        assert f"{good} PASSED" in captured.out
