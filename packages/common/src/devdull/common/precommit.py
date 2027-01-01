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
    selected = {
        Path(relative): status
        for status, relative in _parse_staged_diff(output)
        if _eligible_path(Path(relative), suffix_set, excludes)
    }
    if selected:
        _reject_unstaged_changes(repository, selected)
    return [
        (selected[relative], root / relative, relative)
        for relative in sorted(selected)
        if (root / relative).is_file() and not (root / relative).is_symlink()
    ]


def _reject_unstaged_changes(repository: Repo, selected: dict[Path, str]) -> None:
    """Require the selected index paths to match the working tree before scanning."""
    try:
        output = repository.git.diff(
            "--name-only", "--no-renames", "--no-ext-diff", "--no-textconv", "-z"
        )
    except GitCommandError as exc:
        raise ValueError(
            f"Unable to compare the working tree with the index: {exc}"
        ) from exc
    changed = selected.keys() & {Path(name) for name in output.split("\0") if name}
    if changed:
        names = ", ".join(repr(path.as_posix()) for path in sorted(changed))
        raise ValueError(
            f"Staged files also have unstaged changes: {names}. "
            "Stage the intended contents or set aside the unstaged edits before "
            "running --pre-commit."
        )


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
