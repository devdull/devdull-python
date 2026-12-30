"""Format the files selected for a latest-commit controller run."""

from collections.abc import Iterable

from devdull.common.precommit import latest_commit_changes, precommit_has_paths
from devdull.orchestrator.discovery import Capability


def capable_with_files(capabilities: Iterable[Capability]) -> list[Capability]:
    """Keep wrappers that support pre-commit and own a HEAD file."""
    return [
        capability
        for capability in capabilities
        if capability.tool is not None
        and capability.tool.supports_pre_commit
        and precommit_has_paths(
            capability.tool.pre_commit_suffixes,
            capability.tool.pre_commit_excludes,
        )
    ]


def selected_changes(capabilities: Iterable[Capability]) -> list[tuple[str, str]]:
    """Return the deduplicated HEAD files owned by selected wrappers."""
    changes: dict[str, str] = {}
    for capability in capabilities:
        tool = capability.tool
        if tool is None:
            continue
        for status, filename in latest_commit_changes(
            suffixes=tool.pre_commit_suffixes,
            excludes=tool.pre_commit_excludes,
        ):
            changes[filename] = status
    return [(changes[filename], filename) for filename in sorted(changes)]


def print_selected_changes(capabilities: Iterable[Capability]) -> None:
    """List checked HEAD files using Git's short-status style."""
    print("files checked from HEAD:")
    for status, filename in selected_changes(capabilities):
        print(f" {status} {filename}")
    print(flush=True)
