"""Find JSON files within the selected context without scanning tool environments."""

# Recursive source discovery intentionally follows the same safety contract.
# pylint: disable=duplicate-code

import os
from pathlib import Path

from devdull.common.discovery import is_project_excluded
from devdull.wjson.constants import IGNORED_DIRECTORIES


def discover(paths: list[str]) -> list[Path]:
    """Return a sorted, unique inventory before validation begins."""
    sources: set[Path] = set()
    for argument in paths or ["."]:
        path = Path(argument).resolve()
        if (
            path.is_file()
            and path.suffix.lower() == ".json"
            and not is_project_excluded(path)
        ):
            sources.add(path)
        elif path.is_dir():
            sources.update(_walk(path))
        else:
            raise ValueError(
                f"JSON file or directory not found or unsupported: {argument}"
            )
    return sorted(sources)


def _walk(root: Path) -> list[Path]:
    sources: list[Path] = []
    for directory, children, files in os.walk(root, onerror=_walk_error):
        if is_project_excluded(Path(directory)):
            children[:] = []
            continue
        children[:] = [
            name
            for name in children
            if name not in IGNORED_DIRECTORIES
            and not (Path(directory) / name / "pyvenv.cfg").is_file()
        ]
        sources.extend(
            (Path(directory) / name).resolve()
            for name in files
            if Path(name).suffix.lower() == ".json"
            and not is_project_excluded(Path(directory) / name)
        )
    return sources


def _walk_error(error: OSError) -> None:
    raise error
