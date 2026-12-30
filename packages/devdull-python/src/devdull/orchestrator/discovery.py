"""Discover registered providers in the current Python environment."""

import shutil
from collections import Counter
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from devdull.common.tool_modes import ToolMode
from devdull.common.tools import TOOL_ENTRY_POINT_GROUP, Tool


@dataclass(frozen=True)
class Capability:  # pylint: disable=too-many-instance-attributes
    """An installed registration, its origin and any availability problem."""

    name: str
    distribution: str
    version: str
    location: str
    tool: Tool | None
    problem: str = ""
    executables: tuple[str, ...] = ()
    mode: ToolMode = ToolMode.ENABLE


def discover() -> list[Capability]:
    """Inspect providers without allowing one broken registration to hide others."""
    points = sorted(
        metadata.entry_points(group=TOOL_ENTRY_POINT_GROUP), key=lambda p: p.name
    )
    counts = Counter(point.name for point in points)
    return [_inspect(point, counts[point.name] > 1) for point in points]


def _inspect(point: metadata.EntryPoint, duplicate: bool) -> Capability:
    distribution = point.dist
    origin = (
        distribution.metadata["Name"] if distribution else "unknown distribution",
        distribution.version if distribution else "unknown",
        (
            str(Path(str(distribution.locate_file(""))).resolve())
            if distribution
            else "unknown"
        ),
    )
    try:
        if duplicate:
            raise ValueError("Duplicate tool registration")
        tool = point.load()
        if not isinstance(tool, Tool) or tool.name != point.name:
            raise ValueError(
                "Registration must provide a Tool with the registered name"
            )
        target = metadata.EntryPoint(
            name=tool.name, value=tool.entry_point, group="console_scripts"
        )
        if not target.attr:
            raise ValueError(
                "Tool entry point must reference a callable (module:function)"
            )
        problems, executables = _requirements(tool)
        return Capability(
            point.name, *origin, tool, "; ".join(problems), tuple(executables)
        )
    # Third-party plugin imports can raise arbitrary exceptions. Keep them local.
    # pylint: disable-next=broad-exception-caught
    except Exception as exc:  # noqa: BLE001
        return Capability(point.name, *origin, None, str(exc) or type(exc).__name__)


def _requirements(tool: Tool) -> tuple[list[str], list[str]]:
    problems, executables = [], []
    for name in tool.required_distributions:
        try:
            metadata.version(name)
        except metadata.PackageNotFoundError:
            problems.append(f"Missing distribution: {name}")
    for name in tool.required_executables:
        path = shutil.which(name)
        if path:
            executables.append(f"{name}: {path}")
        else:
            problems.append(f"Executable not on PATH: {name}")
    return problems, executables
