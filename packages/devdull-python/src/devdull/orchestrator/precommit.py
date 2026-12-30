"""Format staged files selected for a pre-commit controller run."""

from collections.abc import Iterable

from devdull.common.precommit import precommit_has_paths, staged_changes
from devdull.orchestrator.discovery import Capability


def capable_with_files(capabilities: Iterable[Capability]) -> list[Capability]:
    """Keep wrappers that support pre-commit and own a staged file."""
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
    """Return the deduplicated staged files owned by selected wrappers."""
    changes: dict[str, str] = {}
    for capability in capabilities:
        tool = capability.tool
        if tool is None:
            continue
        for status, filename in staged_changes(
            suffixes=tool.pre_commit_suffixes,
            excludes=tool.pre_commit_excludes,
        ):
            changes[filename] = status
    return [(changes[filename], filename) for filename in sorted(changes)]


def print_selected_changes(capabilities: Iterable[Capability]) -> None:
    """List checked staged files using Git's short-status style."""
    print("staged files checked:")
    for status, filename in selected_changes(capabilities):
        print(f" {status} {filename}")
    print(flush=True)
