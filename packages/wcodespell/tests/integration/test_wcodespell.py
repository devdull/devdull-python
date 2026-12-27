import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from dev.dull.wcodespell.cli import main


pytestmark = pytest.mark.integration


@pytest.fixture
def samples(tmp_path):
    source = Path(__file__).resolve().parents[1] / "failures"
    destination = tmp_path / "samples"
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns("README.md"))
    return destination


def test_reports_each_scanned_file(tmp_path, samples, capsys):
    report = tmp_path / "reports" / "TEST-wcodespell.xml"
    assert main(["-o", str(report), str(samples)]) == 1
    output = capsys.readouterr().out
    assert "Wcodespell session starts" in output
    assert "codespell [json]" in output
    assert "discovered testpaths:" in output
    assert "collected 3 files" in output
    assert f"{samples / 'valid.txt'} PASSED" in output
    assert f"{samples / 'typo.txt'} FAILED" in output
    assert "short test summary info" in output
    assert "2 failed, 1 passed" in output
    root = ET.parse(report).getroot()
    assert root.attrib == {"tests": "3", "failures": "2", "errors": "0", "skipped": "0"}
    cases = {Path(case.get("file")).name: case for case in root.findall(".//testcase")}
    assert cases["valid.txt"].find("failure") is None
    assert cases["typo.txt"].find("failure").get("type") == "CodespellViolation"
    assert "teh" in cases["typo.txt"].find("failure").get("message")
    assert "recieve" in cases["multiple.txt"].find("failure").get("message")


def test_reports_native_encoding_warning_and_leaves_ambiguous_column_unset(
    tmp_path, capsys
):
    source = tmp_path / "source.txt"
    source.write_bytes("caf\u00e9 teh teh\nThis is teh sample.\n".encode("latin-1"))
    report = tmp_path / "TEST-wcodespell.xml"

    assert main(["-o", str(report), str(source), str(tmp_path)]) == 1

    output = capsys.readouterr().out
    assert "collected 1 files" in output
    assert "This is teh sample.\n     |         ^^^" in output
    assert "(line 1)" in output
    case = ET.parse(report).find(".//testcase")
    assert "Trying next encoding" in case.find("system-out").text
    diagnostics = json.loads(case.find("failure").text)
    assert [item["location"] for item in diagnostics] == [
        {"row": 1, "column": None},
        {"row": 1, "column": None},
        {"row": 2, "column": 9},
    ]


@pytest.mark.parametrize(
    "suffix,config",
    [
        (".cfg", "[codespell]\nignore-words-list = teh\nskip = multiple.txt\n"),
        (
            ".toml",
            '[tool.codespell]\nignore-words-list = "teh"\nskip = "multiple.txt"\n',
        ),
    ],
)
def test_config_controls_words_and_file_discovery(tmp_path, samples, suffix, config):
    config_path = tmp_path / ("config" + suffix)
    config_path.write_text(config)
    report = tmp_path / "TEST-wcodespell.xml"
    assert main(["-c", str(config_path), "-o", str(report), str(samples)]) == 0
    root = ET.parse(report).getroot()
    assert root.attrib == {"tests": "2", "failures": "0", "errors": "0", "skipped": "0"}
    assert {Path(case.get("file")).name for case in root.findall(".//testcase")} == {
        "valid.txt",
        "typo.txt",
    }


def test_hidden_binary_and_overlapping_paths_are_not_misreported(tmp_path, samples):
    (samples / ".hidden.txt").write_text("teh\n")
    (samples / "binary.dat").write_bytes(b"teh\0binary")
    generated = samples / "build"
    generated.mkdir()
    (generated / "copy.txt").write_text("teh\n")
    report = tmp_path / "TEST-wcodespell.xml"
    assert main(["-o", str(report), str(samples), str(samples / "valid.txt")]) == 1
    root = ET.parse(report).getroot()
    assert root.attrib["tests"] == "3"


def test_generated_test_reports_are_excluded_on_repeated_scans(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "source.txt").write_text("correct text\n")
    (tmp_path / "TEST-wcodespell.xml").write_text("teh existing report\n")
    nested = tmp_path / "reports"
    nested.mkdir()
    other_report = nested / "TEST-other.xml"
    other_report.write_text("teh generated report\n")
    config = tmp_path / "spell.cfg"
    config.write_text("[codespell]\nskip = spell.cfg\n")

    for _ in range(2):
        assert main(["--config", str(config), "."]) == 0
        root = ET.parse(tmp_path / "TEST-wcodespell.xml").getroot()
        assert [case.get("file") for case in root.findall(".//testcase")] == [
            "source.txt"
        ]
        assert other_report.read_text() == "teh generated report\n"


def test_explicit_report_as_output_is_never_overwritten(tmp_path, capsys):
    source = tmp_path / "TEST-source.xml"
    source.write_text("original source\n")
    assert main(["-o", str(source), str(source)]) == 2
    assert source.read_text() == "original source\n"
    assert "report destination is a scanned source file" in capsys.readouterr().err


def test_report_destination_check_failure_does_not_overwrite(
    tmp_path, monkeypatch, capsys
):
    source = tmp_path / "TEST-source.xml"
    source.write_text("original source\n")

    def fail_check(*_args):
        raise PermissionError("cannot compare files")

    monkeypatch.setattr(Path, "samefile", fail_check)
    assert main(["-o", str(source), str(source)]) == 2
    assert source.read_text() == "original source\n"
    assert "cannot compare files" in capsys.readouterr().err


def test_custom_output_in_scan_still_preserves_existing_source(tmp_path):
    source = tmp_path / "report.xml"
    source.write_text("original source\n")
    assert main(["-o", str(source), str(tmp_path)]) == 2
    assert source.read_text() == "original source\n"


def test_explicit_test_report_is_not_scanned(tmp_path):
    source = tmp_path / "TEST-other.xml"
    source.write_text("teh generated report\n")
    output = tmp_path / "spelling.xml"
    assert main(["-o", str(output), str(source)]) == 0
    assert ET.parse(output).getroot().attrib["tests"] == "0"
    assert source.read_text() == "teh generated report\n"


def test_write_configuration_is_rejected_without_changing_sources(
    tmp_path, samples, capsys
):
    config = tmp_path / "codespell.cfg"
    config.write_text("[codespell]\nwrite-changes =\n")
    report = tmp_path / "TEST-wcodespell.xml"
    before = (samples / "typo.txt").read_bytes()
    assert main(["-c", str(config), "-o", str(report), str(samples)]) == 2
    captured = capsys.readouterr()
    assert "write-changes" in captured.err
    assert (samples / "typo.txt").read_bytes() == before
    assert ET.parse(report).getroot().find(".//testcase/error") is not None


def test_missing_config_is_reported_as_tool_error(tmp_path, samples, capsys):
    report = tmp_path / "TEST-wcodespell.xml"
    assert (
        main(["-c", str(tmp_path / "missing.cfg"), "-o", str(report), str(samples)])
        == 2
    )
    captured = capsys.readouterr()
    assert " ERRORS " in captured.out
    assert "configuration not found" in captured.err
    assert ET.parse(report).getroot().find(".//testcase/error") is not None


def test_version_combines_wrapper_and_codespell(capsys):
    assert main(["--version"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["name"] == "wcodespell"
    assert output["version"]
    assert output["backends"]["codespell"]


def test_required_tools_are_available(check_tool_requirements):
    check_tool_requirements("wcodespell")
