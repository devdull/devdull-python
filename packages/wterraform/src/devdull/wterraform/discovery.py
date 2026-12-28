"""Discover native Terraform inputs and the module context TFLint loads."""

# Recursive source discovery intentionally follows the same safety contract.
# pylint: disable=duplicate-code

import os
from pathlib import Path

from devdull.common.discovery import is_project_excluded

SOURCE_SUFFIXES = (".tf", ".tfvars", ".tfvar", ".tf.json", ".tfvars.json")
IGNORED_DIRECTORIES = frozenset({".terraform", ".git", ".venv"})
VARIABLE_SUFFIXES = (".tfvars", ".tfvar", ".tfvars.json")


def is_source(path: Path) -> bool:
    """Return whether this is a supported Terraform source or variable file."""
    return path.name.endswith(SOURCE_SUFFIXES)


def discover(paths: list[str]) -> list[Path]:
    """Include sibling source/variable files when a module is selected."""
    selected: set[Path] = set()
    for argument in paths or ["."]:
        path = Path(argument).resolve()
        if path.is_dir():
            selected.update(_walk(path))
        elif path.is_file() and is_source(path) and not is_project_excluded(path):
            selected.add(path)
        else:
            raise ValueError(
                f"Terraform file or directory not found or unsupported: {argument}"
            )
    # TFLint evaluates complete modules, including sibling Terraform inputs.
    for module in {path.parent for path in selected}:
        selected.update(
            path.resolve()
            for path in module.iterdir()
            if path.is_file() and is_source(path)
            and not is_project_excluded(path)
        )
    return sorted(selected)


def _walk(root: Path) -> list[Path]:
    sources: list[Path] = []
    for directory, children, files in os.walk(root, onerror=_walk_error):
        if is_project_excluded(Path(directory)):
            children[:] = []
            continue
        children[:] = [name for name in children if name not in IGNORED_DIRECTORIES]
        sources.extend(
            (Path(directory) / name).resolve()
            for name in files
            if is_source(Path(name))
            and not is_project_excluded(Path(directory) / name)
        )
    return sources


def _walk_error(error: OSError) -> None:
    raise error
