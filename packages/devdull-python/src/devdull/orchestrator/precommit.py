"""Format staged files selected for a pre-commit controller run."""

from collections.abc import Iterable

from devdull.common.precommit import (
    StagedInventory,
    selected_staged_changes,
    staged_inventory,
)
from devdull.orchestrator.discovery import Capability


def capable_with_files(
    capabilities: Iterable[Capability],
    inventory: StagedInventory | None = None,
) -> list[Capability]:
    """Keep wrappers that support pre-commit and own a staged file."""
    inventory = inventory or staged_inventory()
    return [
        capability
        for capability in capabilities
        if capability.tool is not None
        and capability.tool.supports_pre_commit
        and selected_staged_changes(
            inventory,
            suffixes=capability.tool.pre_commit_suffixes,
            excludes=capability.tool.pre_commit_excludes,
        )
    ]


def selected_changes(
    capabilities: Iterable[Capability],
    inventory: StagedInventory | None = None,
) -> list[tuple[str, str]]:
    """Return the deduplicated staged files owned by selected wrappers."""
    inventory = inventory or staged_inventory()
    changes: dict[str, str] = {}
    for capability in capabilities:
        tool = capability.tool
        if tool is None:
            continue
        for change in selected_staged_changes(
            inventory,
            suffixes=tool.pre_commit_suffixes,
            excludes=tool.pre_commit_excludes,
        ):
            changes[change.relative.as_posix()] = change.status
    return [(changes[filename], filename) for filename in sorted(changes)]


def selected_paths(
    capabilities: Iterable[Capability],
    inventory: StagedInventory,
) -> dict[str, list[str]]:
    """Return the exact staged paths each selected wrapper should inspect."""
    paths: dict[str, list[str]] = {}
    for capability in capabilities:
        tool = capability.tool
        if tool is None:
            continue
        paths[capability.name] = [
            str(change.path)
            for change in selected_staged_changes(
                inventory,
                suffixes=tool.pre_commit_suffixes,
                excludes=tool.pre_commit_excludes,
            )
        ]
    return paths


def print_selected_changes(
    capabilities: Iterable[Capability],
    inventory: StagedInventory | None = None,
) -> None:
    """List checked staged files using Git's short-status style."""
    print("staged files checked:")
    for status, filename in selected_changes(capabilities, inventory):
        print(f" {status} {filename}")
    print(flush=True)
