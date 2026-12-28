"""Tests for wcodespell."""

# Wrapper integration suites intentionally exercise the same CLI contract.
# pylint: disable=duplicate-code

import json
import shutil
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path
from typing import Never

import pytest
from devdull.wcodespell.cli import main

pytestmark = pytest.mark.integration


@pytest.fixture(name="samples")
def fixture_samples(tmp_path: Path) -> Path:
    """Provide the samples fixture."""
    source = Path(__file__).resolve().parents[1] / "failures"
    destination = tmp_path / "samples"
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns("README.md"))
    return destination


def test_reports_each_scanned_file(
    tmp_path: Path, samples: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test reports each scanned file."""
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
    cases = {
        Path(case.attrib["file"]).name: case for case in root.findall(".//testcase")
    }
    assert cases["valid.txt"].find("failure") is None
    typo = cases["typo.txt"].find("failure")
    multiple = cases["multiple.txt"].find("failure")
    assert typo is not None and multiple is not None
    assert typo.attrib["type"] == "CodespellViolation"
    assert "teh" in typo.attrib["message"]
    assert "recieve" in multiple.attrib["message"]


def test_reports_native_encoding_warning_and_leaves_ambiguous_column_unset(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test reports native encoding warning and leaves ambiguous column unset."""
    source = tmp_path / "source.txt"
    source.write_bytes("caf\u00e9 teh teh\nThis is teh sample.\n".encode("latin-1"))
    report = tmp_path / "TEST-wcodespell.xml"

    assert main(["-o", str(report), str(source), str(tmp_path)]) == 1

    output = capsys.readouterr().out
    assert "collected 1 files" in output
    assert "This is teh sample.\n     |         ^^^" in output
    assert "(line 1)" in output
    case = ET.parse(report).find(".//testcase")
    assert case is not None
    assert "Trying next encoding" in case.findtext("system-out", "")
    diagnostics = json.loads(case.findtext("failure", ""))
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
def test_config_controls_words_and_file_discovery(
    tmp_path: Path, samples: Path, suffix: str, config: str
) -> None:
    """Test config controls words and file discovery."""
    config_path = tmp_path / ("config" + suffix)
    config_path.write_text(config)
    report = tmp_path / "TEST-wcodespell.xml"
    assert main(["-c", str(config_path), "-o", str(report), str(samples)]) == 0
    root = ET.parse(report).getroot()
    assert root.attrib == {"tests": "2", "failures": "0", "errors": "0", "skipped": "0"}
    assert {Path(case.attrib["file"]).name for case in root.findall(".//testcase")} == {
        "valid.txt",
        "typo.txt",
    }


def test_hidden_binary_and_overlapping_paths_are_not_misreported(
    tmp_path: Path, samples: Path
) -> None:
    """Test hidden binary and overlapping paths are not misreported."""
    (samples / ".hidden.txt").write_text("teh\n")
    (samples / "binary.dat").write_bytes(b"teh\0binary")
    generated = samples / "build"
    generated.mkdir()
    (generated / "copy.txt").write_text("teh\n")
    report = tmp_path / "TEST-wcodespell.xml"
    assert main(["-o", str(report), str(samples), str(samples / "valid.txt")]) == 1
    root = ET.parse(report).getroot()
    assert root.attrib["tests"] == "3"


def test_generated_test_reports_are_excluded_on_repeated_scans(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test generated test reports are excluded on repeated scans."""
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


def test_explicit_report_as_output_is_never_overwritten(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test explicit report as output is never overwritten."""
    source = tmp_path / "TEST-source.xml"
    source.write_text("original source\n")
    assert main(["-o", str(source), str(source)]) == 2
    assert source.read_text() == "original source\n"
    assert "report destination is a scanned source file" in capsys.readouterr().err


def test_report_destination_check_failure_does_not_overwrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test report destination check failure does not overwrite."""
    source = tmp_path / "TEST-source.xml"
    source.write_text("original source\n")

    def fail_check(*_args: object) -> Never:
        """Implement the fail check helper."""
        raise PermissionError("cannot compare files")

    monkeypatch.setattr(Path, "samefile", fail_check)
    assert main(["-o", str(source), str(source)]) == 2
    assert source.read_text() == "original source\n"
    assert "cannot compare files" in capsys.readouterr().err


def test_custom_output_in_scan_still_preserves_existing_source(tmp_path: Path) -> None:
    """Test custom output in scan still preserves existing source."""
    source = tmp_path / "report.xml"
    source.write_text("original source\n")
    assert main(["-o", str(source), str(tmp_path)]) == 2
    assert source.read_text() == "original source\n"


def test_explicit_test_report_is_not_scanned(tmp_path: Path) -> None:
    """Test explicit test report is not scanned."""
    source = tmp_path / "TEST-other.xml"
    source.write_text("teh generated report\n")
    output = tmp_path / "spelling.xml"
    assert main(["-o", str(output), str(source)]) == 0
    assert ET.parse(output).getroot().attrib["tests"] == "0"
    assert source.read_text() == "teh generated report\n"


def test_write_configuration_is_rejected_without_changing_sources(
    tmp_path: Path, samples: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test write configuration is rejected without changing sources."""
    config = tmp_path / "codespell.cfg"
    config.write_text("[codespell]\nwrite-changes =\n")
    report = tmp_path / "TEST-wcodespell.xml"
    before = (samples / "typo.txt").read_bytes()
    assert main(["-c", str(config), "-o", str(report), str(samples)]) == 2
    captured = capsys.readouterr()
    assert "write-changes" in captured.err
    assert (samples / "typo.txt").read_bytes() == before
    assert ET.parse(report).getroot().find(".//testcase/error") is not None


def test_missing_config_is_reported_as_tool_error(
    tmp_path: Path, samples: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test missing config is reported as tool error."""
    report = tmp_path / "TEST-wcodespell.xml"
    assert (
        main(["-c", str(tmp_path / "missing.cfg"), "-o", str(report), str(samples)])
        == 2
    )
    captured = capsys.readouterr()
    assert " ERRORS " in captured.out
    assert "configuration not found" in captured.err
    assert ET.parse(report).getroot().find(".//testcase/error") is not None


def test_version_combines_wrapper_and_codespell(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Test version combines wrapper and codespell."""
    assert main(["--version"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["name"] == "wcodespell"
    assert output["version"]
    assert output["backends"]["codespell"]


def test_required_tools_are_available(
    check_tool_requirements: Callable[[str], None],
) -> None:
    """Test required tools are available."""
    check_tool_requirements("wcodespell")
