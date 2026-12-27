"""Find JSON files within the selected context without scanning tool environments."""

import os
from pathlib import Path

from dev.dull.wjson.constants import IGNORED_DIRECTORIES


def discover(paths: list[str]) -> list[Path]:
    """Return a sorted, unique inventory before validation begins."""
    sources: set[Path] = set()
    for argument in paths or ["."]:
        path = Path(argument).resolve()
        if path.is_file() and path.suffix.lower() == ".json":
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
        )
    return sources


def _walk_error(error: OSError) -> None:
    raise error
