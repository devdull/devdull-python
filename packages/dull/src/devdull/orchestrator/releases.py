"""Read release metadata without downloading or installing backend packages."""

import json
import platform
import re
import sys
from collections.abc import Iterator
from functools import cache
from typing import Any
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from devdull.common.tools import BackendSource
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.tags import Tag, sys_tags
from packaging.utils import (
    InvalidSdistFilename,
    InvalidWheelFilename,
    parse_sdist_filename,
    parse_wheel_filename,
)
from packaging.version import InvalidVersion, Version

_PYTHON_INDEX = "application/vnd.pypi.simple.v1+json"
_GITHUB_RELEASES = "application/vnd.github+json"


def validate_source(url: str) -> None:
    """Require an HTTPS release endpoint without embedded credentials."""
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None:
        raise ValueError(
            "Release sources must be HTTPS URLs without embedded credentials."
        )


def _get_json(url: str, accept: str) -> tuple[Any, str]:
    validate_source(url)
    request = Request(url, headers={"Accept": accept, "User-Agent": "dev-devdull"})
    with urlopen(request, timeout=8) as response:  # nosec B310: HTTPS validated
        validate_source(response.geturl())
        return json.load(response), response.headers.get("Link", "")


@cache
def _python_tags() -> frozenset[Tag]:
    return frozenset(sys_tags())


def _distribution_version(filename: str, local_python: bool) -> Version | None:
    try:
        if filename.endswith(".whl"):
            _, version, _, tags = parse_wheel_filename(filename)
            return version if not local_python or tags & _python_tags() else None
        _, version = parse_sdist_filename(filename)
        return version
    except (InvalidSdistFilename, InvalidWheelFilename, InvalidVersion):
        return None


def _python_releases(
    url: str, constraint: SpecifierSet, local_python: bool
) -> Iterator[Version]:
    data, _ = _get_json(url, _PYTHON_INDEX)
    if not isinstance(data, dict) or not isinstance(data.get("files"), list):
        raise TypeError("Expected Python Simple Index JSON metadata.")
    exact_pin = any(
        spec.operator in ("==", "===") and not spec.version.endswith(".*")
        for spec in constraint
    )
    python = platform.python_version()
    for file in data["files"]:
        if file.get("yanked", False) is not False and not exact_pin:
            continue
        if local_python and (requires_python := file.get("requires-python")):
            try:
                if not SpecifierSet(requires_python).contains(python, prereleases=True):
                    continue
            except InvalidSpecifier:
                continue
        version = _distribution_version(file["filename"], local_python)
        if version is not None:
            yield version


def _native_platform() -> tuple[str, str]:
    operating_system = "windows" if sys.platform == "win32" else sys.platform
    machine = platform.machine().lower()
    architecture = {
        "x86_64": "amd64",
        "aarch64": "arm64",
        "i386": "386",
        "i686": "386",
        "armv7l": "arm",
    }.get(machine, machine)
    return operating_system, architecture


def _hashicorp_releases(url: str) -> Iterator[str]:
    data, _ = _get_json(url, "application/json")
    if not isinstance(data, dict) or not isinstance(data.get("versions"), dict):
        raise TypeError("Expected a HashiCorp release index.")
    operating_system, architecture = _native_platform()
    for release in data["versions"].values():
        if any(
            build["os"] == operating_system and build["arch"] == architecture
            for build in release["builds"]
        ):
            yield release["version"]


def _github_releases(url: str, name: str, prereleases: bool) -> Iterator[str]:
    operating_system, architecture = _native_platform()
    asset = f"{name}_{operating_system}_{architecture}.zip"
    page = f"{url}{'&' if '?' in url else '?'}per_page=100"
    visited = set()
    while page:
        if page in visited:
            raise TypeError("Release metadata contains a pagination loop.")
        visited.add(page)
        data, link = _get_json(page, _GITHUB_RELEASES)
        if not isinstance(data, list):
            raise TypeError("Expected a GitHub release list.")
        for release in data:
            if release.get("draft") or (release.get("prerelease") and not prereleases):
                continue
            if any(item["name"] == asset for item in release["assets"]):
                yield release["tag_name"]
        following = re.search(r'<([^>]+)>;\s*rel="next"', link)
        page = following[1] if following else ""


def _allowed(
    versions: Iterator[str | Version], constraint: SpecifierSet
) -> Iterator[Version]:
    for version in versions:
        try:
            parsed = Version(version) if isinstance(version, str) else version
        except InvalidVersion:
            continue
        if constraint.contains(parsed, prereleases=bool(constraint.prereleases)):
            yield parsed


def newest_release(
    source: BackendSource, constraint: SpecifierSet, *, local_python: bool
) -> Version | None:
    """Return the newest published matching release for the relevant runtime."""
    if source.kind == "python-index":
        versions: Iterator[str | Version] = _python_releases(
            source.url, constraint, local_python
        )
    elif source.kind == "hashicorp":
        versions = _hashicorp_releases(source.url)
    else:
        versions = _github_releases(
            source.url, source.name, bool(constraint.prereleases)
        )
    return max(_allowed(versions, constraint), default=None)
