"""Scope a uv workspace lock to each project's dependency graph."""

import tomllib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from devdull.common.discovery import filtered_walk, is_generated_directory


@dataclass(frozen=True)
class WorkspaceProject:
    """The original project directory and its scoped lock data."""

    directory: Path
    lock: dict[str, Any]


@dataclass(frozen=True)
class WorkspaceSelection:
    """A workspace root and the project directory selected within it."""

    root: Path
    project: Path


def project_directories(root: Path) -> list[Path]:
    """Find Python manifests under the requested directory."""
    projects = set()
    for directory, _children, files in filtered_walk(
        root,
        lambda parent, name: (
            not name.startswith(".")
            and name not in {"__pycache__", "node_modules", "site-packages"}
            and not is_generated_directory(parent / name)
        ),
    ):
        parent = Path(directory)
        if "pyproject.toml" in files:
            projects.add(parent)
    if any(
        (root / name).is_file()
        for name in (
            "uv.lock",
            "poetry.lock",
            "Pipfile",
            "Pipfile.lock",
            "pip.lock",
            "requirements.txt",
        )
    ) or any(root.glob("pylock*.toml")):
        projects.add(root)
    return sorted(projects or {root})


def workspace_projects(directory: Path) -> list[WorkspaceProject]:
    """Return scopes for the root and every member recorded in its uv.lock."""
    project = directory / "pyproject.toml"
    lock_path = directory / "uv.lock"
    if not project.is_file() or not lock_path.is_file():
        return []
    config = _read_toml(project)
    if "workspace" not in config.get("tool", {}).get("uv", {}):
        return []
    lock = _read_toml(lock_path)
    graph = _LockGraph(lock.get("package", []))
    manifest = lock.get("manifest", {})
    root_package = graph.project_at(".")
    scopes = [
        WorkspaceProject(
            directory,
            _scope_lock(
                lock, graph, root_package, manifest.get("dependency-groups", {})
            ),
        )
    ]
    for name in manifest.get("members", []):
        package = graph.member(name)
        path = (directory / _project_path(package)).resolve()
        if path == directory:
            continue
        if (
            not path.is_relative_to(directory)
            or not (path / "pyproject.toml").is_file()
        ):
            raise ValueError(
                f"uv.lock member {name!r} has no project under {directory}."
            )
        scopes.append(WorkspaceProject(path, _scope_lock(lock, graph, package, {})))
    return sorted(scopes, key=lambda scope: scope.directory)


def resolve_workspace_selection(path: Path) -> WorkspaceSelection:
    """Map a changed dependency file to its owning uv workspace and member."""
    candidate = path.resolve()
    project = candidate if candidate.is_dir() else candidate.parent
    for parent in (project, *project.parents):
        manifest = parent / "pyproject.toml"
        lock = parent / "uv.lock"
        if not manifest.is_file() or not lock.is_file():
            continue
        config = _read_toml(manifest)
        if "workspace" in config.get("tool", {}).get("uv", {}):
            member = project if project.is_relative_to(parent) else parent
            return WorkspaceSelection(parent, member)
    return WorkspaceSelection(project, project)


def _read_toml(path: Path) -> dict[str, Any]:
    with path.open("rb") as stream:
        return tomllib.load(stream)


def _project_path(package: dict[str, Any]) -> str:
    source = package.get("source", {})
    return str(
        source.get("editable") or source.get("virtual") or source.get("directory") or ""
    )


class _LockGraph:
    def __init__(self, packages: list[dict[str, Any]]) -> None:
        self.packages = packages
        self.by_name: dict[str, list[int]] = defaultdict(list)
        for index, package in enumerate(packages):
            self.by_name[package["name"]].append(index)

    def project_at(self, path: str) -> dict[str, Any] | None:
        """Look up the project at a workspace-relative path."""
        return next(
            (package for package in self.packages if _project_path(package) == path),
            None,
        )

    def member(self, name: str) -> dict[str, Any]:
        """Look up a named workspace member's local package."""
        for index in self.by_name[name]:
            if _project_path(self.packages[index]):
                return self.packages[index]
        raise ValueError(f"Missing workspace member {name!r} in uv.lock.")

    def reachable(self, seeds: list[dict[str, Any]]) -> dict[int, set[str]]:
        """Follow locked edges, retaining version forks and activated extras."""
        pending = seeds.copy()
        reached: dict[int, set[str]] = {}
        while pending:
            edge = pending.pop()
            matches = [
                index
                for index in self.by_name[edge["name"]]
                if all(
                    key not in edge or edge[key] == self.packages[index].get(key)
                    for key in ("version", "source")
                )
            ]
            if not matches:
                raise ValueError(f"Unresolved dependency {edge['name']!r} in uv.lock.")
            for index in matches:
                package = self.packages[index]
                if index not in reached:
                    reached[index] = set()
                    pending.extend(package.get("dependencies", []))
                for extra in set(edge.get("extra", [])) - reached[index]:
                    reached[index].add(extra)
                    pending.extend(
                        package.get("optional-dependencies", {}).get(extra, [])
                    )
        return reached


def _scope_lock(
    lock: dict[str, Any],
    graph: _LockGraph,
    project: dict[str, Any] | None,
    groups: dict[str, Any],
) -> dict[str, Any]:
    if project:
        seeds = [
            {
                "name": project["name"],
                "source": project["source"],
                "extra": list(project.get("optional-dependencies", {})),
            }
        ]
        seeds.extend(
            edge
            for items in project.get("dev-dependencies", {}).values()
            for edge in items
        )
    else:
        seeds = []
    seeds.extend(edge for items in groups.values() for edge in items)
    packages = []
    for index, extras in sorted(graph.reachable(seeds).items()):
        package = graph.packages[index]
        if package is project:
            packages.append(package)
            continue
        # Only the selected project contributes its development groups.
        scoped = {
            key: value for key, value in package.items() if key != "dev-dependencies"
        }
        if "optional-dependencies" in scoped:
            scoped["optional-dependencies"] = {
                name: edges
                for name, edges in scoped["optional-dependencies"].items()
                if name in extras
            }
        packages.append(scoped)
    return {
        **{
            key: value
            for key, value in lock.items()
            if key not in {"manifest", "package"}
        },
        "manifest": {
            "members": [project["name"]] if project else [],
            "dependency-groups": groups,
        },
        "package": packages,
    }
