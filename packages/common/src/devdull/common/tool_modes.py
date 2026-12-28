"""Read the project-wide execution modes shared by the controller workflows."""

import tomllib
from enum import StrEnum, auto
from pathlib import Path


class ToolMode(StrEnum):
    """How the controller should handle a registered tool."""

    ENABLE = auto()
    DISABLE = auto()
    WARNING = auto()


def load_tool_modes() -> dict[str, ToolMode]:
    """Merge parent settings and apply the nearest package's overrides."""
    directory = Path.cwd()
    projects = []
    for parent in (directory, *directory.parents):
        project = parent / "pyproject.toml"
        if project.is_file():
            projects.append(project)
        if (parent / ".git").exists():
            break

    modes: dict[str, ToolMode] = {}
    for project in reversed(projects):
        modes.update(_read_modes(project))
    return modes


def _read_modes(project: Path) -> dict[str, ToolMode]:
    with project.open("rb") as stream:
        settings = tomllib.load(stream)
    for key in ("tool", "devdull", "tools"):
        settings = settings.get(key, {})
        if not isinstance(settings, dict):
            raise ValueError(  # noqa: TRY004 - Invalid project configuration.
                f"{project}: tool.devdull.tools must be a table."
            )

    modes: dict[str, ToolMode] = {}
    for name, value in settings.items():
        try:
            modes[name] = ToolMode(value)
        except ValueError as exc:
            raise ValueError(
                f"{project}: Invalid mode for {name}: {value!r}. "
                f"Choose from {', '.join(ToolMode)}."
            ) from exc
    return modes
