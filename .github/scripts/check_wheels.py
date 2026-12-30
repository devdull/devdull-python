"""Verify the workspace wheels and their installed versions before release."""

import json
import subprocess
import sys
import tomllib
from email.parser import BytesParser
from importlib.metadata import distribution
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version


def main(wheel_dir: Path) -> None:
    """Check filenames, wheel metadata, and versions exposed by installed commands."""
    workspace = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    release = Version(workspace["project"]["version"])
    if len(release.release) != 3:
        raise SystemExit("The release version must include MAJOR.MINOR.PATCH.")
    projects = {}
    for member in workspace["tool"]["uv"]["workspace"]["members"]:
        for manifest in Path.cwd().glob(f"{member}/pyproject.toml"):
            project = tomllib.loads(manifest.read_text(encoding="utf-8"))["project"]
            if Version(project["version"]) != release:
                raise SystemExit(f"{manifest} must use release version {release}.")
            name = canonicalize_name(project["name"]).replace("-", "_")
            projects[f"{name}-{release}"] = project

    expected = {f"{name}-py3-none-any.whl" for name in projects}
    actual = {wheel.name for wheel in wheel_dir.glob("*.whl")}
    if not expected or actual != expected:
        raise SystemExit(
            f"Unexpected wheel set. Missing: {sorted(expected - actual)}. "
            f"Extra: {sorted(actual - expected)}."
        )

    for stem, project in sorted(projects.items()):
        check_wheel(wheel_dir / f"{stem}-py3-none-any.whl", project, release)


def check_wheel(wheel: Path, project: dict[str, Any], release: Version) -> None:
    """Verify one wheel's metadata and its installed commands."""
    dist_info = f"{wheel.name.removesuffix('-py3-none-any.whl')}.dist-info"
    parser = BytesParser()
    with ZipFile(wheel) as archive:
        tags = parser.parsebytes(archive.read(f"{dist_info}/WHEEL"))
        metadata = parser.parsebytes(archive.read(f"{dist_info}/METADATA"))
    if tags.get_all("Tag") != ["py3-none-any"]:
        raise SystemExit(f"{wheel.name} has unexpected internal wheel tags.")
    if (
        canonicalize_name(metadata["Name"]) != canonicalize_name(project["name"])
        or Version(metadata["Version"]) != release
        or SpecifierSet(metadata.get("Requires-Python", ""))
        != SpecifierSet(project.get("requires-python", ""))
    ):
        raise SystemExit(f"{wheel.name} metadata differs from pyproject.toml.")

    installed = distribution(project["name"])
    if Version(installed.version) != release:
        raise SystemExit(f"{installed.name} installed as {installed.version}.")
    for command in project.get("scripts", {}):
        output = subprocess.run(
            [command, "--version"],
            check=True,
            capture_output=True,
            encoding="utf-8",
            timeout=120,
        )
        if Version(json.loads(output.stdout)["version"]) != release:
            raise SystemExit(f"{command} --version must report {release}.")
    print(f"Verified {wheel.name}", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
