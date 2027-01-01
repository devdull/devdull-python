"""Select existing staged files from the Git index for focused checks."""

import argparse
import json
import os
from dataclasses import dataclass
from pathlib import Path

from devdull.common.tools import Tool
from git import InvalidGitRepositoryError, NoSuchPathError, Repo
from git.exc import GitCommandError

_EXCLUDED_PATH_PARTS = (("tests", "failures"),)
PRE_COMMIT_PATHS_ENV = "DEVDULL_PRE_COMMIT_PATHS"


@dataclass(frozen=True)
class StagedChange:
    """One eligible staged change and its repository paths."""

    status: str
    path: Path
    relative: Path


@dataclass(frozen=True)
class StagedInventory:
    """A snapshot of staged changes and paths modified outside the index."""

    changes: tuple[StagedChange, ...]
    unstaged: frozenset[Path]


def add_precommit_argument(parser: argparse.ArgumentParser) -> None:
    """Expose the shared staged-file scan option on a wrapper."""
    parser.add_argument(
        "--pre-commit",
        action="store_true",
        help="Inspect only staged files added, copied, modified, or renamed.",
    )


def staged_paths(
    *,
    suffixes: tuple[str, ...] = (),
    excludes: tuple[str, ...] = (),
) -> list[str]:
    """Return staged regular files that match the supplied filters."""
    return [
        str(change.path)
        for change in selected_staged_changes(
            staged_inventory(), suffixes=suffixes, excludes=excludes
        )
    ]


def staged_changes(
    *,
    suffixes: tuple[str, ...] = (),
    excludes: tuple[str, ...] = (),
) -> list[tuple[str, str]]:
    """Return Git-style status codes and repository-relative changed paths."""
    return [
        (change.status, change.relative.as_posix())
        for change in selected_staged_changes(
            staged_inventory(), suffixes=suffixes, excludes=excludes
        )
    ]


def staged_inventory() -> StagedInventory:
    """Read one snapshot of staged and unstaged Git changes."""
    try:
        repository = Repo(Path.cwd(), search_parent_directories=True)
    except (InvalidGitRepositoryError, NoSuchPathError) as exc:
        raise ValueError("--pre-commit requires a Git working tree.") from exc
    if repository.bare:
        raise ValueError("--pre-commit requires a non-bare Git working tree.")
    root = Path(repository.working_tree_dir or repository.working_dir).resolve()
    try:
        output = repository.git.diff(
            "--cached",
            "--name-status",
            "--diff-filter=ACMR",
            "--find-renames",
            "-z",
        )
    except GitCommandError as exc:
        raise ValueError(f"Unable to inspect staged Git changes: {exc}") from exc
    try:
        unstaged_output = repository.git.diff(
            "--name-only", "--no-renames", "--no-ext-diff", "--no-textconv", "-z"
        )
    except GitCommandError as exc:
        raise ValueError(
            f"Unable to compare the working tree with the index: {exc}"
        ) from exc
    changes = tuple(
        StagedChange(status, root / relative, Path(relative))
        for status, relative in sorted(
            _parse_staged_diff(output), key=lambda item: Path(item[1])
        )
    )
    return StagedInventory(
        changes=changes,
        unstaged=frozenset(
            Path(name) for name in unstaged_output.split("\0") if name
        ),
    )


def selected_staged_changes(
    inventory: StagedInventory,
    *,
    suffixes: tuple[str, ...] = (),
    excludes: tuple[str, ...] = (),
) -> list[StagedChange]:
    """Filter an inventory and reject partially staged selected files."""
    suffix_set = {suffix.casefold() for suffix in suffixes}
    selected = [
        change
        for change in inventory.changes
        if _eligible_path(change.relative, suffix_set, excludes)
    ]
    changed = inventory.unstaged & {change.relative for change in selected}
    if changed:
        names = ", ".join(repr(path.as_posix()) for path in sorted(changed))
        raise ValueError(
            f"Staged files also have unstaged changes: {names}. "
            "Stage the intended contents or set aside the unstaged edits before "
            "running --pre-commit."
        )
    return [
        change
        for change in selected
        if change.path.is_file() and not change.path.is_symlink()
    ]


def _parse_staged_diff(output: str) -> list[tuple[str, str]]:
    """Parse NUL-separated name-status records returned by GitPython."""
    changes = []
    fields = iter(output.split("\0"))
    for status in fields:
        if not status:
            break
        relative = next(fields, "")
        if status[0] in {"R", "C"}:
            relative = next(fields, "")
        if relative:
            changes.append((status[0], relative))
    return changes


def _eligible_path(
    relative: Path,
    suffixes: set[str],
    excludes: tuple[str, ...],
) -> bool:
    """Apply wrapper filters to the index path before looking at the working tree."""
    if relative.name.startswith("TEST-") and relative.suffix.lower() == ".xml":
        return False
    parts = relative.parts
    if any(_path_excluded(relative, item) for item in excludes):
        return False
    if any(
        parts[index : index + len(excluded)] == excluded
        for excluded in _EXCLUDED_PATH_PARTS
        for index in range(len(parts) - len(excluded) + 1)
    ):
        return False
    return not suffixes or any(
        relative.name.casefold().endswith(value) for value in suffixes
    )


def _path_excluded(path: Path, pattern: str) -> bool:
    if pattern.endswith("/"):
        directory = pattern.rstrip("/")
        return directory in path.parts
    return path.as_posix() == pattern or path.match(pattern)


def resolve_scan_paths(
    paths: list[str],
    pre_commit: bool,
    *,
    suffixes: tuple[str, ...] = (),
    excludes: tuple[str, ...] = (),
) -> list[str]:
    """Select explicit paths or staged paths for a wrapper."""
    if not pre_commit:
        return paths
    if paths:
        raise ValueError("--pre-commit cannot be combined with explicit paths.")
    if encoded_paths := os.environ.get(PRE_COMMIT_PATHS_ENV):
        try:
            selected = json.loads(encoded_paths)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid {PRE_COMMIT_PATHS_ENV} value: {exc}") from exc
        if not isinstance(selected, list) or not all(
            isinstance(path, str) for path in selected
        ):
            raise ValueError(
                f"{PRE_COMMIT_PATHS_ENV} must contain a JSON array of paths."
            )
        return selected
    return staged_paths(suffixes=suffixes, excludes=excludes)


def resolve_tool_paths(args: argparse.Namespace, tool: Tool) -> list[str]:
    """Resolve positional paths through the tool's registered pre-commit policy."""
    return resolve_scan_paths(
        getattr(args, "paths", []),
        args.pre_commit,
        suffixes=tool.pre_commit_suffixes,
        excludes=tool.pre_commit_excludes,
    )


def precommit_has_paths(
    suffixes: tuple[str, ...], excludes: tuple[str, ...] = ()
) -> bool:
    """Return whether the index contains an eligible staged file."""
    return bool(staged_paths(suffixes=suffixes, excludes=excludes))
