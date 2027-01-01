"""Compare real backend versions with releases allowed by the wrapper and project."""

import json
import shutil
import sys
import tomllib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from enum import StrEnum
from functools import partial
from http.client import HTTPException
from importlib.metadata import PackageNotFoundError, requires
from pathlib import Path

from devdull.common.tools import BackendSource
from devdull.orchestrator.discovery import Capability
from devdull.orchestrator.releases import newest_release, validate_source
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version


class ReleaseStatus(StrEnum):
    """Result of comparing an installed backend with its allowed releases."""

    NOT_APPLICABLE = "N/A"
    UNAVAILABLE = "UNAVAILABLE"
    ERROR = "ERROR"
    NO_MATCH = "NO MATCH"
    OUTSIDE_CONSTRAINT = "OUTSIDE CONSTRAINT"
    OUTDATED = "OUTDATED"
    CURRENT = "CURRENT"
    AHEAD = "AHEAD"


@dataclass(frozen=True)
class BackendPolicy:
    """Optional project-specific release source and additional pin or range."""

    source: str | None = None
    constraint: str = ""


@dataclass(frozen=True)
class BackendStatus:
    """A single backend comparison suitable for terminal and JSON output."""

    wrapper: str
    backend: str
    installed: str | None
    latest_allowed: str | None = None
    constraint: str = ""
    source: str | None = None
    status: ReleaseStatus = ReleaseStatus.NOT_APPLICABLE


def _load_policies(project: Path) -> dict[str, BackendPolicy]:
    if not project.is_file():
        return {}
    with project.open("rb") as stream:
        section = tomllib.load(stream)
    for name in ("tool", "devdull", "outdated"):
        section = section.get(name, {})
        if not isinstance(section, dict):
            raise TypeError("tool.devdull.outdated must be a table in pyproject.toml.")
    policies: dict[str, BackendPolicy] = {}
    for backend, settings in section.items():
        if not isinstance(settings, dict) or settings.keys() - {"source", "constraint"}:
            raise TypeError(
                f"tool.devdull.outdated.{backend} accepts only source and constraint."
            )
        source = settings.get("source")
        constraint = settings.get("constraint", "")
        if ("source" in settings and not isinstance(source, str)) or not isinstance(
            constraint, str
        ):
            raise ValueError(f"tool.devdull.outdated.{backend} values must be strings.")
        if source is not None:
            validate_source(source)
        try:
            SpecifierSet(constraint)
        except ValueError as exc:
            raise ValueError(
                f"Invalid constraint for {backend}: {constraint!r}."
            ) from exc
        policies[canonicalize_name(backend)] = BackendPolicy(source, constraint)
    return policies


def _requirements(distribution: str) -> list[Requirement]:
    try:
        dependencies = requires(distribution) or []
    except PackageNotFoundError:
        return []
    requirements = [Requirement(dependency) for dependency in dependencies]
    return [
        item for item in requirements if item.marker is None or item.marker.evaluate()
    ]


def _compare(
    row: BackendStatus,
    source: BackendSource | None,
    policy: BackendPolicy,
    requirements: list[Requirement],
    local_python: bool,
) -> BackendStatus:
    if source is not None and policy.source is not None:
        source = replace(source, url=policy.source)
    row = replace(row, source=source.url if source else None)
    try:
        constraint = SpecifierSet(
            ",".join(
                filter(
                    None,
                    [
                        source.constraint if source else "",
                        policy.constraint,
                        *(str(item.specifier) for item in requirements),
                    ],
                )
            )
        )
        row = replace(row, constraint=str(constraint))
        if row.installed is None:
            return replace(row, status=ReleaseStatus.UNAVAILABLE)
        if source is None:
            return row
        installed = Version(next(iter(row.installed.split()), ""))
        latest = newest_release(source, constraint, local_python=local_python)
    except (
        OSError,
        HTTPException,
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        print(f"devdull-python: {row.wrapper}/{row.backend}: {exc}", file=sys.stderr)
        return replace(row, status=ReleaseStatus.ERROR)
    if latest is None:
        return replace(row, status=ReleaseStatus.NO_MATCH)
    if not constraint.contains(installed, prereleases=True):
        status = ReleaseStatus.OUTSIDE_CONSTRAINT
    elif installed < latest:
        status = ReleaseStatus.OUTDATED
    else:
        status = ReleaseStatus.CURRENT if installed == latest else ReleaseStatus.AHEAD
    return replace(row, latest_allowed=str(latest), status=status)


def _uses_local_python(name: str, executables: set[str]) -> bool:
    if name not in executables:
        return True
    location = shutil.which(name)
    return location is not None and Path(location).parent == Path(sys.executable).parent


def _check_tool(
    capability: Capability,
    probe: Callable[[Capability], dict[str, str | None]],
    policies: dict[str, BackendPolicy],
) -> list[BackendStatus]:
    if capability.tool is None:
        print(
            f"devdull-python: {capability.name}: {capability.problem}",
            file=sys.stderr,
        )
        return [
            BackendStatus(capability.name, "-", None, status=ReleaseStatus.UNAVAILABLE)
        ]
    tool = capability.tool
    installed: dict[str, str | None] = {
        canonicalize_name(name): value for name, value in probe(capability).items()
    }
    native: dict[str, BackendSource] = {
        canonicalize_name(source.name): source for source in tool.backend_sources
    }
    distributions = set(map(canonicalize_name, tool.required_distributions))
    executables: set[str] = set(map(canonicalize_name, tool.required_executables))
    requirements = _requirements(capability.distribution)
    rows = []
    for name in sorted(installed.keys() | native.keys() | distributions | executables):
        row = BackendStatus(tool.name, name, installed.get(name))
        policy = policies.get(name, BackendPolicy())
        declared = [
            item for item in requirements if canonicalize_name(item.name) == name
        ]
        source = native.get(name)
        if name in distributions and (
            policy.source or not any(item.url for item in declared)
        ):
            source = source or BackendSource(
                name, "python-index", f"https://pypi.org/simple/{name}/"
            )
        rows.append(
            _compare(
                row,
                source,
                policy,
                declared,
                name in distributions and _uses_local_python(name, executables),
            )
        )
    return rows or [BackendStatus(tool.name, "-", None)]


def _print_table(rows: list[BackendStatus]) -> None:
    values = [
        ("Tool", "Backend", "Installed", "Latest allowed", "Constraint", "Status")
    ]
    values.extend(
        (
            row.wrapper,
            row.backend,
            row.installed or "-",
            row.latest_allowed or "-",
            row.constraint or "-",
            row.status,
        )
        for row in rows
    )
    widths = [max(map(len, column)) for column in zip(*values, strict=True)]
    for row in values:
        print(
            "  ".join(
                value.ljust(width) for value, width in zip(row, widths, strict=True)
            ).rstrip()
        )


def show_outdated(
    capabilities: list[Capability],
    probe: Callable[[Capability], dict[str, str | None]],
    *,
    as_json: bool,
) -> int:
    """Report update availability without modifying the environment."""
    policies = _load_policies(Path("pyproject.toml"))
    check = partial(_check_tool, probe=probe, policies=policies)
    with ThreadPoolExecutor(max_workers=max(1, min(8, len(capabilities)))) as executor:
        rows = [row for group in executor.map(check, capabilities) for row in group]
    if as_json:
        print(json.dumps({"backends": [asdict(row) for row in rows]}, indent=2))
    else:
        _print_table(rows)
    has_errors = any(
        row.status in (ReleaseStatus.ERROR, ReleaseStatus.UNAVAILABLE) for row in rows
    )
    return 2 if has_errors else 0
