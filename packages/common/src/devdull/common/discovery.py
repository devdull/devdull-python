"""Shared exclusions for generated directories in recursive source scans."""

import argparse
import json
import os
import re
import tomllib
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass
from enum import StrEnum, auto
from fnmatch import fnmatchcase
from pathlib import Path

OUTPUT_DIRECTORIES = ("build", "dist")
VIRTUALENV_PATTERNS = (".venv*", "venv", ".env", "env")
PLATFORM_ENV = "DEVDULL_PLATFORM"
_PLATFORM_SCAN_ENV = "DEVDULL_RESOLVED_PLATFORM_SCAN"


class Platform(StrEnum):
    """Supported platforms."""

    GITHUB = auto()
    AZURE_DEVOPS = auto()
    GITLAB = auto()
    CIRCLECI = auto()


PLATFORM_CONFIG_DIRS: dict[Platform, frozenset[str]] = {
    Platform.GITHUB: frozenset({".github"}),
    Platform.AZURE_DEVOPS: frozenset({".azure-pipelines", ".azuredevops"}),
    Platform.GITLAB: frozenset({".gitlab"}),
    Platform.CIRCLECI: frozenset({".circleci"}),
}


@dataclass(frozen=True)
class PlatformScan:
    """A platform and its resolved, project-specific folder names."""

    platform: Platform
    folders: frozenset[str]

    def worker_environment(self) -> dict[str, str]:
        """Pass the resolved scope to a child without reading project settings again."""
        return {_PLATFORM_SCAN_ENV: json.dumps([self.platform, sorted(self.folders)])}


def platform_name(platform: str | None = None) -> Platform:
    """Resolve a platform from an explicit value or the inherited default."""
    value = (
        platform
        if platform is not None
        else (os.environ.get(PLATFORM_ENV) or Platform.GITHUB)
    )
    key = re.sub(r"[\s_-]+", "", value).casefold()
    for member in Platform:
        if key == member.value.replace("_", ""):
            return member
    raise ValueError(f"Unknown platform {value!r}. Choose from {', '.join(Platform)}.")


def add_platform_argument(parser: argparse.ArgumentParser) -> None:
    """Expose the shared platform selector on a scan command."""

    def parse_platform(value: str) -> Platform:
        try:
            return platform_name(value)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(str(exc)) from exc

    parser.add_argument(
        "--platform",
        type=parse_platform,
        help=(
            "Platform folders to include: github (default), azure-devops, "
            "gitlab or circleci."
        ),
    )


def resolve_platform_scan(platform: Platform | None = None) -> PlatformScan:
    """Resolve a standalone scan, or reuse the scope supplied by the controller."""
    inherited = os.environ.get(_PLATFORM_SCAN_ENV)
    if platform is None and inherited:
        try:
            value, folders = json.loads(inherited)
            selected = Platform(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("Invalid platform scope supplied by dull.") from exc
        if not isinstance(folders, list) or not all(
            isinstance(name, str) for name in folders
        ):
            raise ValueError("Invalid folder list supplied by dull.")
        return PlatformScan(selected, frozenset(folders))
    selected = platform or platform_name()
    return PlatformScan(selected, _platform_config_dirs(selected))


def _platform_config_dirs(platform: Platform) -> frozenset[str]:
    """Combine the selected platform with the working project's extra folder names."""
    defaults = PLATFORM_CONFIG_DIRS[platform]
    project = Path("pyproject.toml")
    if not project.is_file():
        return defaults
    with project.open("rb") as stream:
        settings = tomllib.load(stream)
    for section in ("tool", "devdull", "discovery"):
        settings = settings.get(section, {})
        if not isinstance(settings, dict):
            raise TypeError("tool.devdull.discovery must be a table in pyproject.toml.")
    folders = settings.get("include-folders", [])
    if not isinstance(folders, list) or any(
        not isinstance(name, str) or not re.fullmatch(r"\.[\w-][\w.-]*", name)
        for name in folders
    ):
        raise ValueError(
            "tool.devdull.discovery.include-folders must be a list of "
            "dot-prefixed folder names."
        )
    return defaults.union(folders)


def hidden_path_globs(
    separator: str, folders: Collection[str], *, include_virtualenvs: bool = False
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Match hidden names while keeping the permitted directories open."""
    allowed = set(folders)
    if include_virtualenvs:
        allowed.update((".env", ".venv"))
    next_characters: dict[str, set[str]] = {}
    for name in sorted(allowed):
        for index in range(1, len(name)):
            next_characters.setdefault(name[:index], set()).add(name[index])
        if not (name == ".venv" and include_virtualenvs):
            next_characters.setdefault(name, set())
    names = tuple(
        f"{prefix}[!{''.join(sorted(characters))}{separator}]*"
        for prefix, characters in next_characters.items()
    )
    prefixes = tuple(
        prefix for prefix in next_characters if prefix != "." and prefix not in allowed
    )
    return names, prefixes


def is_generated_directory(path: Path) -> bool:
    """Identify build outputs and virtual environments."""
    return (
        path.name in OUTPUT_DIRECTORIES
        or any(fnmatchcase(path.name, pattern) for pattern in VIRTUALENV_PATTERNS)
        or (path / "pyvenv.cfg").is_file()
    )


def raise_walk_error(error: OSError) -> None:
    """Propagate recursive discovery errors from ``os.walk``."""
    raise error


def filtered_walk(
    root: Path, child_filter: Callable[[Path, str], bool]
) -> Iterator[tuple[str, list[str], list[str]]]:
    """Walk a tree after retaining only children accepted by ``child_filter``."""
    for directory, children, files in os.walk(root, onerror=raise_walk_error):
        parent = Path(directory)
        children[:] = [
            name for name in children if child_filter(parent, name)
        ]
        yield directory, children, files


def is_generated_file(path: Path, root: Path) -> bool:
    """Check only ancestor directories beneath the requested scan root."""
    if path.name.startswith("TEST-") and path.suffix.lower() == ".xml":
        return True
    return any(
        parent != root
        and parent.is_relative_to(root)
        and is_generated_directory(parent)
        for parent in path.parents
    )


def is_project_excluded(path: Path) -> bool:
    """Apply working-project path exclusions to wrappers with native discovery."""
    project = Path("pyproject.toml")
    if not project.is_file():
        return False
    with project.open("rb") as stream:
        settings: object = tomllib.load(stream)
    for section in ("tool", "devdull", "discovery"):
        if not isinstance(settings, dict):
            return False
        settings = settings.get(section, {})
    if not isinstance(settings, dict):
        raise TypeError("tool.devdull.discovery must be a table in pyproject.toml.")
    patterns = settings.get("exclude-paths", [])
    if not isinstance(patterns, list) or any(
        not isinstance(pattern, str) for pattern in patterns
    ):
        raise ValueError(
            "tool.devdull.discovery.exclude-paths must be a list of glob strings."
        )
    root = Path.cwd().resolve()
    resolved = path.resolve()
    try:
        relative = resolved.relative_to(root)
    except ValueError:
        return False
    return any(
        relative.match(pattern)
        or (pattern.startswith("**/") and relative.match(pattern[3:]))
        for pattern in patterns
    )
