"""Discover codespell inputs and normalize its per-file diagnostics."""

# Other wrappers use the same subprocess settings for text diagnostics.
# pylint: disable=duplicate-code

import os
import re
import shutil
import subprocess
import sys
from configparser import Error as ConfigError
from fnmatch import fnmatchcase
from importlib.metadata import version
from pathlib import Path

from codespell_lib._codespell import (
    EX_DATAERR,
    GlobMatch,
    flatten_clean_comma_separated_arguments,
    is_hidden,
    is_text_file,
    parse_options,
)

from dev.dull.common.constants import TEXT_ENCODING
from dev.dull.pytest import FileScanResult


def codespell_version() -> str:
    """Return the installed codespell version."""
    return version("codespell")


def scan(paths: list[str], config: str | None, result: FileScanResult) -> None:
    """Scan selected text files using codespell's configuration and skip rules."""
    if shutil.which("codespell") is None:
        raise FileNotFoundError("codespell was not found on PATH.")
    if config and not Path(config).is_file():
        raise FileNotFoundError(f"codespell configuration not found: {config}")
    config_args = (
        ["--toml" if Path(config).suffix.lower() == ".toml" else "--config", config]
        if config
        else []
    )
    targets = paths or ["."]
    if "-" in targets:
        raise ValueError(
            "Standard input is not supported; provide files or directories."
        )
    try:
        options, _, _ = parse_options([*config_args, "--", *targets])
    except SystemExit as exc:
        raise ValueError(
            "Invalid codespell configuration; see preceding usage."
        ) from exc
    except ConfigError as exc:
        raise ValueError(f"Invalid codespell configuration: {exc}") from exc
    if options.write_changes or options.interactive:
        raise ValueError(
            "codespell write-changes and interactive modes are not supported."
        )
    if (
        options.check_filenames
        or options.summary
        or options.count
        or any(
            value is not None
            for value in (
                options.context,
                options.before_context,
                options.after_context,
            )
        )
    ):
        raise ValueError(
            "codespell filename checks, summaries, counts and context are not supported."
        )
    matcher = GlobMatch(flatten_clean_comma_separated_arguments(options.skip or []))
    files = _discover(targets, matcher, options.check_hidden)
    result.files.extend(sorted({str(Path(filename).resolve()) for filename in files}))
    command = [
        "codespell",
        *config_args,
        "--disable-colors",
        "-q",
        str(options.quiet_level | 34),
    ]
    # Validate the configuration even when no eligible files were found.
    _check(command, os.devnull)
    for filename in files:
        output = _check(command, filename, result)
        for line in output.splitlines():
            prefix = f"{filename}:"
            if not line.startswith(prefix):
                raise ValueError(f"Unrecognized codespell diagnostic: {line}")
            match = re.fullmatch(r"(\d+): (.+)", line[len(prefix) :])
            if match is None:
                raise ValueError(f"Unrecognized codespell diagnostic: {line}")
            result.diagnostics.append(
                {
                    "filename": str(Path(filename).resolve()),
                    "code": "spelling",
                    "message": match[2],
                    "location": {"row": int(match[1]), "column": 1},
                }
            )


def _discover(targets: list[str], matcher: GlobMatch, check_hidden: bool) -> list[str]:
    files: list[str] = []
    for target in sorted(set(targets)):
        if not Path(target).exists():
            raise FileNotFoundError(f"codespell input not found: {target}")
        if is_hidden(target, check_hidden):
            continue
        if os.path.isdir(target):
            for root, dirs, names in os.walk(target, onerror=_raise_walk_error):
                if matcher.match(root) or is_hidden(root, check_hidden):
                    dirs.clear()
                    continue
                dirs[:] = [
                    name
                    for name in dirs
                    if not matcher.match(name) and not is_hidden(name, check_hidden)
                ]
                for name in sorted(names):
                    filename = os.path.join(root, name)
                    if (
                        not is_hidden(name, check_hidden)
                        and not matcher.match(name)
                        and not matcher.match(filename)
                    ):
                        _append_text_file(files, filename)
        elif not matcher.match(target):
            _append_text_file(files, target)
    return list(
        {str(Path(filename).resolve()): filename for filename in files}.values()
    )


def _raise_walk_error(error: OSError) -> None:
    raise error


def _append_text_file(files: list[str], filename: str) -> None:
    path = Path(filename)
    if (
        not fnmatchcase(path.name, "TEST-*.xml")
        and not fnmatchcase(path.resolve().name, "TEST-*.xml")
        and os.path.isfile(filename)
        and is_text_file(filename)
    ):
        files.append(filename)


def _check(
    command: list[str], filename: str, result: FileScanResult | None = None
) -> str:
    checked = subprocess.run(
        [*command, "--", filename],
        capture_output=True,
        text=True,
        encoding=TEXT_ENCODING,
        errors="replace",
        check=False,
    )
    if checked.returncode not in (0, EX_DATAERR):
        raise subprocess.CalledProcessError(
            checked.returncode,
            checked.args,
            output=checked.stdout,
            stderr=checked.stderr,
        )
    if checked.stderr:
        if result is None:
            print(checked.stderr.rstrip(), file=sys.stderr)
        else:
            result.warnings.append(
                {
                    "filename": str(Path(filename).resolve()),
                    "code": "codespell-warning",
                    "message": checked.stderr.rstrip(),
                    "location": {"row": 1, "column": 1},
                    "severity": "warning",
                }
            )
    if checked.returncode == EX_DATAERR and not checked.stdout:
        raise ValueError(
            f"codespell reported an error without diagnostics for {filename}"
        )
    return checked.stdout
