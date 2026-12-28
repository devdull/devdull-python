"""Tests for wruff."""

import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import pytest
from devdull.common.constants import TEXT_ENCODING

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(
    "bad_source,exit_code", [("value = 1\n", 0), ("import os\n", 1)]
)
def test_default_output_lists_all_analysed_files(
    tmp_path: Path, bad_source: str, exit_code: int
) -> None:
    """Test default output lists all analysed files."""
    (tmp_path / "ruff.toml").write_text(
        'exclude = ["excluded.py"]\n[lint]\nselect = ["F401"]\n'
    )
    (tmp_path / "a.py").write_text(bad_source)
    (tmp_path / "z file.py").write_text("value = 1\n")
    (tmp_path / "excluded.py").write_text("import os\n")
    completed = run_wruff(tmp_path)
    assert completed.returncode == exit_code, completed.stderr
    lines = completed.stdout.splitlines()
    expected_files = [
        f"{(tmp_path / 'a.py').resolve()} {'FAILED' if exit_code else 'PASSED'} [ 50%]",
        f"{(tmp_path / 'z file.py').resolve()} PASSED [100%]",
    ]
    file_results = [
        line for line in lines if " PASSED [" in line or " FAILED [" in line
    ]
    assert file_results == expected_files
    assert "Wruff session starts" in completed.stdout
    assert "platform " in completed.stdout
    assert "configfile: automatic per-file discovery by Ruff" in completed.stdout
    assert "testpaths: " in completed.stdout
    assert "collected 2 files" in completed.stdout
    assert "report: JUnit XML -- " in completed.stdout
    assert "ruff [show files] (" in completed.stdout
    assert "ruff [json] (" in completed.stdout
    assert "--show-files" in completed.stdout
    assert "--output-format json" in completed.stdout
    commands = [line for line in lines if line.startswith("ruff [")]
    assert all(not command.endswith(" --") for command in commands)
    if exit_code:
        assert "ruff [full] (" in completed.stdout
        assert "F401" in completed.stdout
        assert "`os` imported but unused" in completed.stdout
        assert "1 | import os" in completed.stdout
        assert "help: Remove unused import: `os`" in completed.stdout
        assert "FAILURES" in completed.stdout
        assert "short test summary info" in completed.stdout
        assert "1 failed, 1 passed in" in lines[-3]
        assert (
            lines[-2] == "Ruff fix guidance "
            "(run fix options with ruff check; Wruff is read-only):"
        )
        assert lines[-1] == "[*] 1 fixable with the `ruff check --fix` option."
    else:
        assert "FAILURES" not in completed.stdout
        assert "2 passed in" in lines[-1]
    assert not any("excluded.py" in line for line in lines)
    assert "\033[" not in completed.stdout
    assert ET.parse(tmp_path / "TEST-wruff.xml").getroot().get("tests") == "2"


def run_wruff(
    directory: Path, *args: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Implement the run wruff helper."""
    environment = dict(os.environ if env is None else env)
    environment["PYTHONIOENCODING"] = TEXT_ENCODING
    return subprocess.run(
        [sys.executable, "-m", "devdull.wruff", *args],
        cwd=directory,
        capture_output=True,
        text=True,
        encoding=TEXT_ENCODING,
        env=environment,
        check=False,
    )


@pytest.mark.parametrize(
    "arguments,report_path",
    [
        (["target", "--ignore", "F841", "--isolated"], "TEST-wruff.xml"),
        (["--ignore", "F841", "target", "--isolated"], "TEST-wruff.xml"),
        (["target", "--ignore=F841", "--isolated"], "TEST-wruff.xml"),
        (["target", "--", "--ignore", "F841", "--isolated"], "TEST-wruff.xml"),
        (
            [
                "--ignore",
                "F841",
                "target",
                "-o",
                "reports/TEST-custom.xml",
                "--isolated",
            ],
            "reports/TEST-custom.xml",
        ),
    ],
)
def test_direct_ruff_options_keep_their_values_and_scan_scope(
    tmp_path: Path, arguments: list[str], report_path: str
) -> None:
    """Test direct ruff options keep their values and scan scope."""
    target = tmp_path / "target"
    target.mkdir()
    original = "import os\n\ndef example():\n    unused_result = 42\n    return 0\n"
    (target / "bad.py").write_text(original)
    (tmp_path / "outside.py").write_text("result = missing_value\n")
    completed = run_wruff(tmp_path, *arguments)
    assert completed.returncode == 1, completed.stderr
    root = ET.parse(tmp_path / report_path).getroot()
    assert root.get("tests") == "1"
    case = root.find(".//testcase")
    assert case is not None
    assert case.get("name") == "target/bad.py"
    diagnostics = json.loads(case.findtext("failure", ""))
    assert [diagnostic["code"] for diagnostic in diagnostics] == ["F401"]
    assert "outside.py" not in completed.stdout
    assert (target / "bad.py").read_text() == original


@pytest.mark.parametrize("inherited_encoding", [None, "cp1252", "ascii"])
def test_ruff_owns_direct_option_validation(
    tmp_path: Path, inherited_encoding: str | None
) -> None:
    """Test ruff owns direct option validation."""
    (tmp_path / "good.py").write_text("value = 1\n")
    executable = shutil.which("ruff")
    assert executable is not None
    expected = subprocess.run(
        [executable, "check", ".", "--ignore", "F841§", "--isolated"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding=TEXT_ENCODING,
        check=False,
    )
    environment = os.environ.copy()
    if inherited_encoding:
        environment["PYTHONIOENCODING"] = inherited_encoding
    completed = run_wruff(
        tmp_path, ".", "--ignore", "F841§", "--isolated", env=environment
    )
    assert completed.returncode == expected.returncode == 2
    assert "F841§" in completed.stderr
    assert expected.stderr.strip() in completed.stderr
    assert "\ufffd" not in completed.stderr
    assert "Invalid Wruff arguments" not in completed.stderr


def test_unicode_paths_survive_piped_output_with_legacy_encoding(
    tmp_path: Path,
) -> None:
    """Test unicode paths survive piped output with legacy encoding."""
    folder = tmp_path / "café_雪"
    folder.mkdir()
    source = folder / "unused_café.py"
    source.write_text("import os\n", encoding=TEXT_ENCODING)
    environment = {**os.environ, "PYTHONIOENCODING": "ascii"}
    completed = run_wruff(folder, "--isolated", env=environment)
    assert completed.returncode == 1, completed.stderr
    assert str(source.resolve()) in completed.stdout
    assert "\ufffd" not in completed.stdout
    report = ET.parse(folder / "TEST-wruff.xml").getroot()
    failure = report.find(".//testcase[@name='unused_café.py']/failure")
    assert failure is not None
    assert failure.text is not None
    assert source.samefile(json.loads(failure.text)[0]["filename"])


def test_ruff_output_format_is_not_abbreviated_to_wruff_output(tmp_path: Path) -> None:
    """Test ruff output format is not abbreviated to wruff output."""
    (tmp_path / "good.py").write_text("value = 1\n")
    completed = run_wruff(tmp_path, ".", "--output-format", "json", "--isolated")
    assert completed.returncode == 2
    error = ET.parse(tmp_path / "TEST-wruff.xml").find(".//error")
    assert error is not None
    assert error.text is not None
    assert "Ruff option conflicts with Wruff reporting: --output-format" in error.text


def test_failures_section_preserves_native_ruff_rendering(tmp_path: Path) -> None:
    """Test failures section preserves native ruff rendering."""
    source = tmp_path / "bad.py"
    original = (
        'import os\n\nsettings = {"region": "north", "region": "south"}\n\n'
        "def duplicate():\n    return 1\n\ndef duplicate():\n    return 2\n"
    )
    source.write_text(original)
    executable = shutil.which("ruff")
    assert executable is not None
    expected = subprocess.run(
        [
            executable,
            "check",
            "--isolated",
            "--no-fix",
            "--no-fix-only",
            "--output-format",
            "full",
            ".",
        ],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        encoding=TEXT_ENCODING,
        check=False,
    )
    completed = run_wruff(tmp_path, "--", "--isolated")
    assert completed.returncode == expected.returncode == 1
    assert (
        expected.stdout.rstrip().replace("`--fix`", "`ruff check --fix`")
        in completed.stdout
    )
    assert completed.stdout.index("FAILURES") < completed.stdout.index("F401")
    assert "previous definition of `duplicate` here" in completed.stdout
    assert 'help: Remove repeated key literal `"region"`' in completed.stdout
    assert "help: Remove unused import: `os`" in completed.stdout
    assert source.read_text() == original


def test_fixability_summary_includes_safe_and_hidden_fixes(tmp_path: Path) -> None:
    """Test fixability summary includes safe and hidden fixes."""
    source = tmp_path / "bad.py"
    original = "import os\n\ndef example():\n    unused_result = 42\n    return 0\n"
    source.write_text(original)
    completed = run_wruff(tmp_path, "--", "--isolated")
    assert completed.returncode == 1, completed.stderr
    summary = (
        "[*] 1 fixable with the `ruff check --fix` option "
        "(1 hidden fix can be enabled with the "
        "`ruff check --fix --unsafe-fixes` option)."
    )
    assert summary in completed.stdout
    assert completed.stdout.index("FAILURES") < completed.stdout.index(summary)
    assert completed.stdout.index(summary) < completed.stdout.index(
        "short test summary info"
    )
    assert completed.stdout.rstrip().endswith(summary)
    assert completed.stdout.count(summary) == 2
    assert (
        completed.stdout.splitlines()[-2]
        == "Ruff fix guidance (run fix options with ruff check; Wruff is read-only):"
    )
    assert (
        "Ruff diagnostics (fix suggestions apply to ruff check; Wruff is read-only):"
        in completed.stdout
    )
    assert source.read_text() == original


def test_short_summary_lists_every_violation_under_its_file(tmp_path: Path) -> None:
    """Test short summary lists every violation under its file."""
    (tmp_path / "bad.py").write_text("import os\nimport sys\nprint(missing_value)\n")
    (tmp_path / "good.py").write_text("value = 1\n")
    completed = run_wruff(tmp_path, "--", "--isolated")
    assert completed.returncode == 1, completed.stderr
    summary = completed.stdout.split("short test summary info", 1)[1]
    assert f"FAILED {(tmp_path / 'bad.py').resolve()}\n" in summary
    assert "  F401: `os` imported but unused (1:8)" in summary
    assert "  F401: `sys` imported but unused (2:8)" in summary
    assert "  F821: Undefined name `missing_value` (3:7)" in summary
    assert "1 failed, 1 passed" in summary
    assert "2 files, 3 diagnostics" in summary
    root = ET.parse(tmp_path / "TEST-wruff.xml").getroot()
    assert root.get("tests") == "2"
    assert root.get("failures") == "1"


def test_per_file_results_respect_config_and_never_fix(tmp_path: Path) -> None:
    """Test per file results respect config and never fix."""
    (tmp_path / "ruff.toml").write_text(
        'fix = true\nfix-only = true\nexclude = ["excluded.py"]\n'
        '[lint]\nselect = ["F401", "F821"]\n'
        '[lint.per-file-ignores]\n"ignored.py" = ["F401"]\n'
    )
    sources = {
        "bad.py": "import os\nprint(undefined)\n",
        "good.py": "x = 1\n",
        "excluded.py": "import os\n",
        "ignored.py": "import os\n",
    }
    for name, source in sources.items():
        (tmp_path / name).write_text(source)
    completed = run_wruff(tmp_path)
    assert completed.returncode == 1, completed.stderr
    root = ET.parse(tmp_path / "TEST-wruff.xml").getroot()
    assert root.get("tests") == "3"
    assert root.get("failures") == "1"
    cases = {case.get("name"): case for case in root.findall(".//testcase")}
    assert set(cases) == {"bad.py", "good.py", "ignored.py"}
    raw = json.loads(cases["bad.py"].findtext("failure", ""))
    assert [d["code"] for d in raw] == ["F401", "F821"]
    assert raw[1]["location"] == {"row": 2, "column": 7}
    for name, source in sources.items():
        assert (tmp_path / name).read_text() == source


def test_caller_rule_override_and_output_environment(tmp_path: Path) -> None:
    """Test caller rule override and output environment."""
    (tmp_path / "bad.py").write_text("import os\n")
    environment = {
        **os.environ,
        "RUFF_OUTPUT_FILE": str(tmp_path / "redirected.txt"),
        "RUFF_OUTPUT_FORMAT": "junit",
    }
    completed = run_wruff(
        tmp_path, "--", "--isolated", "--select", "F821", env=environment
    )
    assert completed.returncode == 0, completed.stderr
    assert ET.parse(tmp_path / "TEST-wruff.xml").getroot().get("tests") == "1"
    assert not (tmp_path / "redirected.txt").exists()


@pytest.mark.parametrize(
    "argument", ["--fix", "--add-noqa", "--diff", "@options.txt", "-qw", "-obad.py"]
)
def test_mutating_options_produce_tool_error(tmp_path: Path, argument: str) -> None:
    """Test mutating options produce tool error."""
    source = tmp_path / "bad.py"
    source.write_text("import os\n")
    completed = run_wruff(tmp_path, "--", argument)
    assert completed.returncode == 2
    assert source.read_text() == "import os\n"
    report = ET.parse(tmp_path / "TEST-wruff.xml")
    assert report.find(".//error") is not None
    case = report.find(".//testcase[@name='bad.py']")
    assert case is not None
    assert case.find("skipped") is not None


@pytest.mark.parametrize(
    "options",
    [
        ["--fix"],
        ["--output-file", "bad.py"],
        ["--output-format", "junit"],
        ["-qo", "bad.py"],
    ],
)
def test_rejected_mode_keeps_discovery_and_caller_exclusions(
    tmp_path: Path, options: list[str]
) -> None:
    """Test rejected mode keeps discovery and caller exclusions."""
    (tmp_path / "ruff.toml").write_text('exclude = ["excluded.py"]\nfix = true\n')
    for name in ("bad.py", "good.py", "excluded.py"):
        (tmp_path / name).write_text("import os\n")
    completed = run_wruff(tmp_path, "--", *options)
    assert completed.returncode == 2
    root = ET.parse(tmp_path / "TEST-wruff.xml").getroot()
    cases = root.findall(".//testcase[skipped]")
    assert {case.get("name") for case in cases} == {"bad.py", "good.py"}
    assert root.get("errors") == "1"
    for name in ("bad.py", "good.py", "excluded.py"):
        assert (tmp_path / name).read_text() == "import os\n"


def test_ruff_validates_unknown_options(tmp_path: Path) -> None:
    """Test ruff validates unknown options."""
    completed = run_wruff(tmp_path, "--", "--not-a-real-ruff-option")
    assert completed.returncode == 2
    error = ET.parse(tmp_path / "TEST-wruff.xml").find(".//error")
    assert error is not None
    assert error.text is not None
    assert "unexpected argument" in error.text
    assert "--not-a-real-ruff-option" in error.text


def test_invalid_config_is_error(tmp_path: Path) -> None:
    """Test invalid config is error."""
    (tmp_path / "ruff.toml").write_text("this is invalid TOML")
    completed = run_wruff(tmp_path)
    assert completed.returncode == 2
    assert ET.parse(tmp_path / "TEST-wruff.xml").find(".//error") is not None
    assert "ERRORS" in completed.stdout
    assert "1 error" in completed.stdout
    assert "PASSED" not in completed.stdout
    assert "exit status 2" in completed.stderr


def test_explicit_path_with_spaces_and_custom_config(tmp_path: Path) -> None:
    """Test explicit path with spaces and custom config."""
    folder = tmp_path / "folder with spaces"
    folder.mkdir()
    (folder / "bad.py").write_text("import os\n")
    (tmp_path / "custom.toml").write_text('[lint]\nselect = ["F821"]\n')
    completed = run_wruff(
        tmp_path,
        str(folder),
        "-o",
        "reports/TEST-custom.xml",
        "--",
        "--config",
        "custom.toml",
    )
    assert completed.returncode == 0, completed.stderr
    assert ET.parse(tmp_path / "reports/TEST-custom.xml").getroot().get("tests") == "1"


def test_empty_directory_produces_zero_test_report(tmp_path: Path) -> None:
    """Test empty directory produces zero test report."""
    completed = run_wruff(tmp_path)
    assert completed.returncode == 0, completed.stderr
    assert ET.parse(tmp_path / "TEST-wruff.xml").getroot().get("tests") == "0"


def test_indentation_error_fails_file_with_raw_ruff_results(tmp_path: Path) -> None:
    """Test indentation error fails file with raw ruff results."""
    source = tmp_path / "runner.py"
    original = (
        "\n" * 16 + '  RUFF_CHECK_COMMAND = "check"   \n'
        'RUFF_OUTPUT_FILE_ENV = "RUFF_OUTPUT_FILE"\n'
    )
    source.write_text(original)
    (tmp_path / "good.py").write_text("value = 1\n")
    executable = shutil.which("ruff")
    assert executable is not None
    ruff = subprocess.run(
        [
            executable,
            "check",
            "--no-fix",
            "--no-fix-only",
            "--output-format",
            "json",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        encoding=TEXT_ENCODING,
        check=False,
    )
    assert ruff.returncode == 1, ruff.stderr
    completed = run_wruff(tmp_path)
    assert completed.returncode == 1, completed.stderr
    root = ET.parse(tmp_path / "TEST-wruff.xml").getroot()
    assert root.get("tests") == "2"
    assert root.get("failures") == "1"
    assert root.get("errors") == "0"
    failure = root.find(".//testcase[@name='runner.py']/failure")
    assert failure is not None
    assert failure.text is not None
    assert json.loads(failure.text) == json.loads(ruff.stdout)
    assert "Unexpected indentation (17:1)" in failure.attrib["message"]
    assert "Expected a statement (18:1)" in failure.attrib["message"]
    assert root.find(".//testcase[@name='good.py']/failure") is None
    assert source.read_text() == original


def test_report_cannot_overwrite_python_source(tmp_path: Path) -> None:
    """Test report cannot overwrite python source."""
    source = tmp_path / "good.py"
    source.write_text("x = 1\n")
    completed = run_wruff(tmp_path, "-o", "good.py")
    assert completed.returncode == 2
    assert source.read_text() == "x = 1\n"
    assert ET.parse(tmp_path / "TEST-wruff.xml").find(".//error") is not None


def test_report_cannot_overwrite_custom_extension_source(tmp_path: Path) -> None:
    """Test report cannot overwrite custom extension source."""
    source = tmp_path / "source.xml"
    source.write_text("x = 1\n")
    completed = run_wruff(
        tmp_path, "source.xml", "-o", "source.xml", "--", "--extension", "xml:python"
    )
    assert completed.returncode == 2
    assert source.read_text() == "x = 1\n"


def test_required_tools_are_available(
    check_tool_requirements: Callable[[str], None],
) -> None:
    """Test required tools are available."""
    check_tool_requirements("wruff")
