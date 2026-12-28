"""Select existing files from the latest Git commit for focused checks."""

import argparse
from pathlib import Path

from devdull.common.tools import Tool
from git import InvalidGitRepositoryError, NoSuchPathError, Repo
from git.exc import GitCommandError

_EXCLUDED_PATH_PARTS = (("tests", "failures"),)


def add_precommit_argument(parser: argparse.ArgumentParser) -> None:
    """Expose the shared latest-commit scan option on a wrapper."""
    parser.add_argument(
        "--pre-commit",
        action="store_true",
        help="Inspect only files added, copied, modified, or renamed in HEAD.",
    )


def latest_commit_paths(
    *,
    suffixes: tuple[str, ...] = (),
    excludes: tuple[str, ...] = (),
) -> list[str]:
    """Return existing regular files from HEAD that match the supplied filters."""
    try:
        repository = Repo(Path.cwd(), search_parent_directories=True)
    except (InvalidGitRepositoryError, NoSuchPathError) as exc:
        raise ValueError("--pre-commit requires a Git working tree.") from exc
    if repository.bare:
        raise ValueError("--pre-commit requires a non-bare Git working tree.")
    try:
        root = Path(repository.working_tree_dir or repository.working_dir).resolve()
        output = repository.git.diff_tree(
            "--no-commit-id",
            "--name-only",
            "-r",
            "--root",
            "--diff-filter=ACMR",
            "-z",
            "HEAD",
        )
    except GitCommandError as exc:
        raise ValueError(f"Unable to inspect the latest Git commit: {exc}") from exc
    suffix_set = {suffix.casefold() for suffix in suffixes}
    selected: set[Path] = set()
    for relative in output.split("\0"):
        if not relative:
            continue
        path = (root / relative).resolve()
        if not path.is_file() or path.is_symlink():
            continue
        if path.name.startswith("TEST-") and path.suffix.lower() == ".xml":
            continue
        try:
            relative_path = path.relative_to(root)
        except ValueError:
            continue
        relative_parts = relative_path.parts
        if any(_path_excluded(relative_path, item) for item in excludes):
            continue
        if any(
            relative_parts[index : index + len(parts)] == parts
            for parts in _EXCLUDED_PATH_PARTS
            for index in range(len(relative_parts) - len(parts) + 1)
        ):
            continue
        if suffix_set and not any(
            path.name.casefold().endswith(value) for value in suffix_set
        ):
            continue
        selected.add(path)
    return [str(path) for path in sorted(selected)]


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
    """Select explicit paths or latest-commit paths for a wrapper."""
    if not pre_commit:
        return paths
    if paths:
        raise ValueError("--pre-commit cannot be combined with explicit paths.")
    return latest_commit_paths(suffixes=suffixes, excludes=excludes)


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
    """Return whether HEAD contains an existing file owned by a wrapper."""
    return bool(latest_commit_paths(suffixes=suffixes, excludes=excludes))
