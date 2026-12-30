"""Select existing staged files from the Git index for focused checks."""

import argparse
from pathlib import Path

from devdull.common.tools import Tool
from git import InvalidGitRepositoryError, NoSuchPathError, Repo
from git.exc import GitCommandError

_EXCLUDED_PATH_PARTS = (("tests", "failures"),)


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
        str(path)
        for _, path, _relative in _staged_records(suffixes, excludes)
    ]


def staged_changes(
    *,
    suffixes: tuple[str, ...] = (),
    excludes: tuple[str, ...] = (),
) -> list[tuple[str, str]]:
    """Return Git-style status codes and repository-relative changed paths."""
    return [
        (status, relative.as_posix())
        for status, _path, relative in _staged_records(suffixes, excludes)
    ]


def _staged_records(
    suffixes: tuple[str, ...],
    excludes: tuple[str, ...],
) -> list[tuple[str, Path, Path]]:
    """Return filtered staged records with absolute and relative paths."""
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
    suffix_set = {suffix.casefold() for suffix in suffixes}
    selected: dict[Path, tuple[str, Path]] = {}
    for status, relative in _parse_staged_diff(output):
        if not relative:
            continue
        path = (root / relative).resolve()
        relative_path = _selected_relative_path(
            path, root, suffix_set, excludes
        )
        if relative_path is not None:
            selected[path] = (status[0], relative_path)
    return [
        (selected[path][0], path, selected[path][1])
        for path in sorted(selected)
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


def _selected_relative_path(
    path: Path,
    root: Path,
    suffixes: set[str],
    excludes: tuple[str, ...],
) -> Path | None:
    """Return the repository-relative path when the change is eligible."""
    if (
        not path.is_file()
        or path.is_symlink()
        or (path.name.startswith("TEST-") and path.suffix.lower() == ".xml")
    ):
        return None
    try:
        relative = path.relative_to(root)
    except ValueError:
        return None
    parts = relative.parts
    if any(_path_excluded(relative, item) for item in excludes):
        return None
    if any(
        parts[index : index + len(excluded)] == excluded
        for excluded in _EXCLUDED_PATH_PARTS
        for index in range(len(parts) - len(excluded) + 1)
    ):
        return None
    if suffixes and not any(path.name.casefold().endswith(value) for value in suffixes):
        return None
    return relative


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
