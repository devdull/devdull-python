"""Collect mypy's source inventory and file-completion callbacks in a child process."""

# Wrapper backends intentionally follow the same safe recursive discovery.
# pylint: disable=duplicate-code

import json
import os
import sys
from pathlib import Path
from typing import Any

# pylint: enable=no-name-in-module
from devdull.common.discovery import is_generated_directory, is_generated_file

# Mypyc extensions expose these names at runtime, but Pylint cannot inspect them.
# pylint: disable=no-name-in-module
from mypy.build import build
from mypy.defaults import RECURSION_LIMIT
from mypy.errors import CompileError
from mypy.find_sources import InvalidSourceList, create_source_list
from mypy.fscache import FileSystemCache
from mypy.main import process_options
from mypy.modulefinder import BuildSource, matches_exclude, matches_gitignore
from mypy.options import BuildType, Options


def _platform_targets(
    path: str, folders: set[str], options: Options, cache: FileSystemCache
) -> list[str]:
    """Supply allowed dot directories as explicit targets because mypy skips them."""
    targets: list[str] = []
    for directory, children, _ in os.walk(path):
        parent = Path(directory)
        children[:] = [
            name
            for name in children
            if (not name.startswith(".") or name in folders)
            and name not in {"__pycache__", "node_modules", "site-packages"}
            and not is_generated_directory(parent / name)
            and not matches_exclude(str(parent / name), options.exclude, cache, False)
            and not (
                options.exclude_gitignore
                and matches_gitignore(str(parent / name), cache, False)
            )
        ]
        targets.extend(str(parent / name) for name in children if name in folders)
    return targets


def _sources(
    paths: list[str], arguments: list[str], folders: set[str], cache: FileSystemCache
) -> tuple[list[BuildSource], Options]:
    if paths:
        # Use a module placeholder so explicit paths override configured targets.
        # The placeholder is never passed to the build.
        _, options = process_options(
            [*arguments, "--module=__wmypy_target__"], fscache=cache
        )
        options.build_type = BuildType.STANDARD
        sources: list[BuildSource] = []
    else:
        sources, options = process_options(
            arguments, require_targets=False, fscache=cache
        )
        if options.build_type == BuildType.MODULE:
            return sources, options
        paths = list(options.files or ["."])
        sources = []

    for path in paths:
        root = Path(path).resolve()
        scopes = (
            [path, *_platform_targets(path, folders, options, cache)]
            if root.is_dir()
            else [path]
        )
        for source in create_source_list(scopes, options, cache, allow_empty_dir=True):
            if source.path and not is_generated_file(Path(source.path).resolve(), root):
                sources.append(source)
    unique = {Path(source.path).resolve(): source for source in sources if source.path}
    return list(unique.values()), options


class Audit:
    """Record audited project files, including clean files and partial results."""

    def __init__(self, folders: set[str]) -> None:
        self.root = Path.cwd().resolve()
        self.folders = folders
        self.files: set[str] = set()
        self.completed: set[str] = set()
        self.messages: list[dict[str, Any]] = []
        self.errors: list[str] = []

    def _include(self, path: Path) -> bool:
        if str(path) in self.files:
            return True
        return (
            path.is_relative_to(self.root)
            and path.is_file()
            and not path.name.startswith(".")
            and not is_generated_file(path, self.root)
            and all(
                not part.startswith(".") or part in self.folders
                for part in path.relative_to(self.root).parts[:-1]
            )
        )

    def flush(self, filename: str | None, messages: list[str], serious: bool) -> None:
        """Keep mypy's diagnostic codes and use its callbacks for completed files."""
        if filename:
            path = Path(filename).resolve()
            if self._include(path):
                self.files.add(str(path))
                if not serious:
                    self.completed.add(str(path))
        for message in messages:
            try:
                record = json.loads(message)
            except ValueError:
                if serious:
                    self.errors.append(message)
                else:
                    print(message, file=sys.stderr)
                continue
            if record["file"]:
                path = Path(record["file"]).resolve()
                if self._include(path) or (
                    record["severity"] == "error" and path.is_file()
                ):
                    self.files.add(str(path))
                    record["file"] = str(path)
                    self.messages.append(record)
                elif record["severity"] == "error":
                    self.errors.append(f"{record['file']}: {record['message']}")
            elif record["severity"] == "error":
                self.errors.append(record["message"])

    def write(self, destination: Path) -> None:
        """Write the audit even if mypy aborts the build."""
        destination.write_text(
            json.dumps(
                {
                    "files": sorted(self.files),
                    "completed": sorted(self.completed),
                    "messages": self.messages,
                    "errors": self.errors,
                }
            ),
            encoding="utf-8",
        )


def _check(audit: Audit, options: list[str], paths: list[str]) -> int:
    cache = FileSystemCache()
    sources, settings = _sources(paths, options, audit.folders, cache)
    audit.files.update(
        str(Path(source.path).resolve())
        for source in sources
        if source.path and Path(source.path).is_file()
    )
    if not sources:
        return 0
    settings.output = "json"
    settings.incremental = False
    settings.cache_dir = os.devnull
    settings.report_dirs.clear()
    settings.num_workers = 0
    try:
        checked = build(sources, settings, flush_errors=audit.flush, fscache=cache)
    except CompileError:
        return 2
    checked.manager.metastore.close()
    if audit.errors:
        return 2
    return int(any(record["severity"] == "error" for record in audit.messages))


def main() -> int:
    """Return mypy's status and write the inventory even on tooling errors."""
    sys.setrecursionlimit(RECURSION_LIMIT)
    destination, folders, *arguments = sys.argv[1:]
    boundary = arguments.index("--")
    options = [
        *arguments[:boundary],
        f"--junit-xml={Path(destination).with_suffix('.xml')}",
    ]
    audit = Audit(set(json.loads(folders)))
    try:
        return _check(audit, options, arguments[boundary + 1 :])
    except (OSError, ValueError, InvalidSourceList) as exc:
        print(f"mypy: {exc}", file=sys.stderr)
        return 2
    finally:
        audit.write(Path(destination))


if __name__ == "__main__":
    raise SystemExit(main())
