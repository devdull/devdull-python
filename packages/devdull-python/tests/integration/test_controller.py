"""Exercise installed metadata and real child processes, including extensions."""

import importlib
import json
import os
import queue
import subprocess
import sys
import threading
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from devdull.pytest import FileScanResult

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(
    "name",
    [
        "wruff",
        "wyamllint",
        "wtomllint",
        "wbandit",
        "wpylint",
        "wmypy",
        "wpymarkdown",
        "wcodespell",
        "wpysentry",
        "wterraform",
        "wcheckov",
        "wjson",
    ],
)
def test_wrapper_displays_session_before_scan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
) -> None:
    """Test wrapper displays session before scan."""
    module = importlib.import_module(f"devdull.{name}.cli")
    if name == "wcheckov":
        monkeypatch.setattr(module, "tool_version", lambda: "checkov test")
    if name == "wterraform":
        monkeypatch.setattr(
            module, "tool_versions", lambda: "terraform test + tflint test"
        )
    if name == "wruff":
        monkeypatch.setattr("devdull.wruff.session.ruff_version", lambda: "ruff test")
    observed = []
    target = tmp_path / ("project" if name == "wpysentry" else "example.txt")

    def scan(*args: object) -> None:
        """Implement the scan helper."""
        observed.append(capsys.readouterr().out)
        next(arg for arg in args if isinstance(arg, FileScanResult)).files.append(
            str(target)
        )

    monkeypatch.setattr(module, "scan", scan)
    assert module.main(["-o", str(tmp_path / "report.xml"), str(target)]) == 0
    assert f"{name.capitalize()} session starts" in observed[0]
    assert "platform " in observed[0]
    assert "rootdir: " in observed[0]
    assert "configfile: " in observed[0]
    assert "testpaths: " in observed[0]
    assert "report: JUnit XML -- " in observed[0]
    assert "collected " not in observed[0]
    output = capsys.readouterr().out
    assert f"{target} PASSED [100%]" in output
    assert f"collected 1 {'projects' if name == 'wpysentry' else 'files'}" in output


@pytest.fixture(name="external_plugins")
def fixture_external_plugins(tmp_path: Path) -> Path:  # pylint: disable=redefined-outer-name
    """Provide the external plugins fixture."""
    installed = tmp_path / "extension-packages"
    installed.mkdir()
    for name, code in [("sample-a", 1), ("sample-b", 0)]:
        module = name.replace("-", "_")
        metadata = installed / f"{module}-1.2.3.dist-info"
        metadata.mkdir()
        (metadata / "METADATA").write_text(
            f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.2.3\n", encoding="utf-8"
        )
        (metadata / "entry_points.txt").write_text(
            f"[devdull.tools]\n{name} = {module}:tool\n", encoding="utf-8"
        )
        (installed / f"{module}.py").write_text(
            "from pathlib import Path\nimport json\nimport sys\n"
            "from devdull.common import Tool\n"
            f'tool = Tool({name!r}, "External checks", "{module}:main")\n'
            "def main(arguments):\n"
            '    with Path("calls.jsonl").open("a", encoding="utf-8") as stream:\n'
            f"        stream.write(json.dumps({{'name': {name!r}, "
            '"args": arguments, "argv": sys.argv, "cwd": str(Path.cwd()), '
            '"python": sys.executable}) + "\\n")\n'
            f'    print("child output: {name}")\n'
            f"    return {code}\n",
            encoding="utf-8",
        )
    return installed


def run_dull(
    directory: Path, *arguments: str, extensions: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Implement the run dull helper."""
    environment = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    if extensions:
        environment["PYTHONPATH"] = os.pathsep.join(
            filter(None, [str(extensions), environment.get("PYTHONPATH")])
        )
    return subprocess.run(
        [sys.executable, "-m", "devdull.orchestrator", *arguments],
        cwd=directory,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


@pytest.mark.parametrize("verbose", [False, True])
def test_list_discovers_third_party_metadata_without_scanning(
    tmp_path: Path, external_plugins: Path, verbose: bool
) -> None:
    """Test list discovers third party metadata without scanning."""
    options = ["--verbose"] if verbose else []
    completed = run_dull(tmp_path, "--list", *options, extensions=external_plugins)
    assert completed.returncode == 0, completed.stderr
    rows = [line.split(maxsplit=3) for line in completed.stdout.splitlines()]
    assert ["sample-a", "1.2.3", "READY", "External checks"] in rows
    assert ("package: sample-a" in completed.stdout) == verbose
    assert (str(external_plugins) in completed.stdout) == verbose
    assert not (tmp_path / "calls.jsonl").exists()


@pytest.mark.parametrize("fail_fast", [False, True])
def test_external_tools_preserve_defaults_and_continue_after_findings(
    tmp_path: Path, external_plugins: Path, fail_fast: bool
) -> None:
    """Test external tools preserve defaults and continue after findings."""
    options = ["--jobs", "1", *(["--fail-fast"] if fail_fast else [])]
    completed = run_dull(
        tmp_path,
        "--check",
        "sample-a",
        "sample-b",
        *options,
        extensions=external_plugins,
    )
    assert completed.returncode == 1, completed.stderr
    calls = [
        json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()
    ]
    assert [call["name"] for call in calls] == ["sample-a", "sample-b"]
    assert all(call["args"] == [] and call["argv"] == [call["name"]] for call in calls)
    assert all(Path(call["cwd"]).samefile(tmp_path) for call in calls)
    assert all(Path(call["python"]).samefile(sys.executable) for call in calls)
    assert "child output: sample-a" in completed.stdout
    assert "sample-a FAILED (exit 1" in completed.stdout
    assert "sample-b PASSED (exit 0" in completed.stdout


def test_selected_tools_preserve_requested_order(
    tmp_path: Path, external_plugins: Path
) -> None:
    """Test selected tools preserve requested order."""
    completed = run_dull(
        tmp_path,
        "--check",
        "--jobs",
        "1",
        "sample-b",
        "sample-a",
        extensions=external_plugins,
    )
    assert completed.returncode == 1, completed.stderr
    calls = [
        json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()
    ]
    assert [call["name"] for call in calls] == ["sample-b", "sample-a"]


def test_markdown_summary_and_exit_status_for_real_child_processes(
    tmp_path: Path, external_plugins: Path
) -> None:
    """Test markdown summary and exit status for real child processes."""
    summary = tmp_path / "reports" / "summary.md"
    completed = run_dull(
        tmp_path,
        "--check",
        "--summary-markdown",
        str(summary),
        "sample-a",
        "sample-b",
        extensions=external_plugins,
    )
    assert completed.returncode == 1, completed.stderr
    content = summary.read_text(encoding="utf-8")
    assert "Overall exit code: 1" in content
    assert "| sample-a | FAILED | 1 |" in content
    assert "| sample-b | PASSED | 0 |" in content
    assert content.index("| sample-a |") < content.index("| sample-b |")


def test_parallel_tools_run_together_and_fail_fast_waits_for_running_tools(
    tmp_path: Path, external_plugins: Path
) -> None:
    """Test parallel tools run together and fail fast waits for running tools."""
    for name in ("sample-a", "sample-b", "sample-c"):
        module = name.replace("-", "_")
        metadata = external_plugins / f"{module}-1.2.3.dist-info"
        metadata.mkdir(exist_ok=True)
        (metadata / "METADATA").write_text(
            f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.2.3\n"
        )
        (metadata / "entry_points.txt").write_text(
            f"[devdull.tools]\n{name} = {module}:tool\n"
        )
        (external_plugins / f"{module}.py").write_text(
            "import time\nfrom pathlib import Path\n"
            "from devdull.common import Tool\n"
            f'tool = Tool({name!r}, "checks", "{module}:main")\n'
            "def main(arguments):\n"
            f"    Path({name!r}).touch()\n"
            "    deadline = time.monotonic() + 10\n"
            '    while (not Path("sample-a").exists() or '
            'not Path("sample-b").exists()):\n'
            "        if time.monotonic() > deadline: "
            'raise RuntimeError("no concurrent scan")\n'
            "        time.sleep(0.01)\n"
            + ("    time.sleep(0.5)\n" if name == "sample-b" else "")
            + f'    print("finished {name}")\n'
            + f"    return {2 if name == 'sample-a' else 0}\n"
        )
    completed = run_dull(
        tmp_path,
        "--check",
        "--jobs",
        "2",
        "--fail-fast",
        "sample-a",
        "sample-b",
        "sample-c",
        extensions=external_plugins,
    )
    assert completed.returncode == 2, completed.stderr
    assert (tmp_path / "sample-a").exists()
    assert (tmp_path / "sample-b").exists()
    assert not (tmp_path / "sample-c").exists()
    assert "finished sample-a" in completed.stdout
    assert "finished sample-b" in completed.stdout
    assert "sample-b PASSED" in completed.stdout
    assert "sample-c SKIPPED (--fail-fast) [100%]" in completed.stdout
    assert "1 passed, 1 skipped, 1 error" in completed.stdout


def test_session_header_is_visible_before_controller_worker_finishes(
    tmp_path: Path, external_plugins: Path
) -> None:
    """Test session header is visible before controller worker finishes."""
    (external_plugins / "sample_a.py").write_text(
        "import time\nfrom pathlib import Path\n"
        "from devdull.common import Tool\n"
        'tool = Tool("sample-a", "checks", "sample_a:main")\n'
        "def main(arguments):\n"
        '    print("=== Sample-a session starts ===")\n'
        '    print("report: JUnit XML -- report.xml", flush=True)\n'
        "    deadline = time.monotonic() + 10\n"
        '    while not Path("release").exists():\n'
        '        if time.monotonic() > deadline: raise RuntimeError("no release")\n'
        "        time.sleep(0.01)\n"
        '    print("finished scanner")\n'
        "    return 0\n"
    )
    environment = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    environment["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(external_plugins), environment.get("PYTHONPATH")])
    )
    with subprocess.Popen(
        [sys.executable, "-m", "devdull.orchestrator", "--check", "sample-a"],
        cwd=tmp_path,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    ) as process:
        lines: queue.Queue[str] = queue.Queue()
        stdout_stream = process.stdout
        assert stdout_stream is not None

        def wait_for_header() -> None:
            """Implement the wait for header helper."""
            for line in stdout_stream:
                if "report: JUnit XML --" in line:
                    lines.put(line)
                    return

        reader = threading.Thread(target=wait_for_header, daemon=True)
        reader.start()
        try:
            assert "report.xml" in lines.get(timeout=5)
            assert process.poll() is None
        finally:
            (tmp_path / "release").touch()
        stdout, stderr = process.communicate(timeout=10)
    assert process.returncode == 0, stderr
    assert "finished scanner" in stdout


def test_package_scan_uses_parent_yamllint_settings(tmp_path: Path) -> None:
    """Resolve the workspace configuration from a package without YAML settings."""
    config = tmp_path / "pyproject.toml"
    config.write_text(
        '[tool.yamllint]\nextends = "default"\nignore = "ignored.yaml"\n'
        '[tool.yamllint.rules]\ntrailing-spaces = "disable"\n',
        encoding="utf-8",
    )
    package = tmp_path / "package"
    package.mkdir()
    (package / "pyproject.toml").write_text('[project]\nname = "sample"\n')
    (package / "settings.yaml").write_text("---\nkey: 1  \n")
    (package / "ignored.yaml").write_text("broken: [\n")

    completed = run_dull(tmp_path, "--check", "wyamllint", "--package", "package")

    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert f"configfile: {config} [tool.yamllint]" in completed.stdout
    cases = ET.parse(package / "TEST-wyamllint.xml").findall(".//testcase")
    assert [case.attrib["file"] for case in cases] == ["settings.yaml"]


@pytest.mark.parametrize("source,expected", [("value = 1\n", 0), ("import os\n", 1)])
def test_actual_wrappers_write_their_separate_default_reports(
    tmp_path: Path, source: str, expected: int
) -> None:
    """Test actual wrappers write their separate default reports."""
    (tmp_path / "example.py").write_text(source, encoding="utf-8")
    (tmp_path / "example.yaml").write_text("---\nvalue: 1\n", encoding="utf-8")
    completed = run_dull(tmp_path, "--check", "wruff", "wyamllint")
    assert completed.returncode == expected, completed.stderr
    ruff = ET.parse(tmp_path / "TEST-wruff.xml").getroot()
    yaml = ET.parse(tmp_path / "TEST-wyamllint.xml").getroot()
    assert ruff.get("tests") == yaml.get("tests") == "1"
    assert ruff.get("failures") == str(expected)
    assert yaml.get("failures") == "0"
    assert "yamllint PASSED" in completed.stdout
    assert not (tmp_path / "TEST-devdull.xml").exists()


def test_renamed_codespell_wrapper_runs_through_controller(tmp_path: Path) -> None:
    """Test renamed codespell wrapper runs through controller."""
    (tmp_path / "example.txt").write_text("teh\n", encoding="utf-8")
    completed = run_dull(tmp_path, "--check", "wcodespell")
    assert completed.returncode == 1, completed.stderr
    root = ET.parse(tmp_path / "TEST-wcodespell.xml").getroot()
    assert root.get("failures") == "1"
    assert "codespell FAILED" in completed.stdout


def test_json_listing_can_be_consumed_directly_from_stdout(
    tmp_path: Path, external_plugins: Path
) -> None:
    """Test json listing can be consumed directly from stdout."""
    completed = run_dull(tmp_path, "--list", "--json", extensions=external_plugins)
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    tools = {tool["name"]: tool for tool in payload["tools"]}
    assert tools["sample-a"]["version"] == "1.2.3"
    assert tools["sample-a"]["status"] == "READY"
    assert Path(tools["sample-a"]["location"]).samefile(external_plugins)
    assert payload["summary"]["total"] == len(payload["tools"])
    assert not (tmp_path / "calls.jsonl").exists()


@pytest.mark.parametrize("source,expected", [("value = 1\n", 0), ("import os\n", 1)])
def test_reports_can_be_written_outside_the_analysed_project(  # pylint: disable=too-many-locals
    tmp_path: Path, source: str, expected: int
) -> None:
    """Test reports can be written outside the analysed project."""
    project = tmp_path / "project"
    project.mkdir()
    (project / "example.py").write_text(source, encoding="utf-8")
    (project / "config.json").write_text('{"enabled": true}\n', encoding="utf-8")
    reports = tmp_path / "reports" / "nested"
    summary = reports / "summary.md"
    completed = run_dull(
        project,
        "--check",
        "wruff",
        "wjson",
        "--output-dir",
        str(reports),
        "--summary-markdown",
        str(summary),
    )
    assert completed.returncode == expected, completed.stderr
    ruff = ET.parse(reports / "TEST-wruff.xml").getroot()
    json_report = ET.parse(reports / "TEST-wjson.xml").getroot()
    assert ruff.get("tests") == json_report.get("tests") == "1"
    assert ruff.get("failures") == str(expected)
    assert json_report.get("failures") == "0"
    assert completed.stdout.startswith(" Dull session starts ".center(80, "="))
    session_output, separator, summary_output = completed.stdout.partition(
        " short test summary info [devdull] ".center(80, "=") + "\n"
    )
    assert separator
    assert "collected 2 tools" in session_output
    assert "devdull-python [--check wruff]:" in session_output
    assert f"{project / 'example.py'} " in session_output
    summary_lines = summary_output.splitlines()
    for line, tool, progress in zip(
        summary_lines[:2], ("ruff", "json"), (50, 100), strict=True
    ):
        assert line.startswith(f"{tool} ")
        assert line.endswith(f"[{progress:3d}%] | Files covered: 1/2 [50.0%]")
    assert f"(2 tools, exit {expected})" in summary_lines[-1]
    assert summary.read_text(encoding="utf-8").count("1/2 [50.0%]") == 2
    assert not list(project.glob("TEST-*.xml"))
    assert (project / "example.py").read_text(encoding="utf-8") == source


def test_existing_file_as_report_directory_fails_before_scanning(
    tmp_path: Path,
) -> None:
    """Test existing file as report directory fails before scanning."""
    output = tmp_path / "reports"
    output.write_text("retain me", encoding="utf-8")
    completed = run_dull(tmp_path, "--check", "wjson", "--output-dir", str(output))
    assert completed.returncode == 2
    assert "devdull-python:" in completed.stderr
    assert output.read_text(encoding="utf-8") == "retain me"
    assert not list(tmp_path.glob("TEST-*.xml"))
