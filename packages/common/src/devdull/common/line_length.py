"""Resolve the shared line-length default without overriding project policy."""

import argparse
import tomllib
from pathlib import Path

from devdull.common.constants import MAX_LINE_LENGTH


def add_line_length_argument(parser: argparse.ArgumentParser) -> None:
    """Expose the shared fallback line length as a wrapper option."""
    parser.add_argument(
        "--line-length",
        type=int,
        default=MAX_LINE_LENGTH,
        help=(
            "Fallback line length; project configuration overrides "
            f"(default: {MAX_LINE_LENGTH})."
        ),
    )


def toml_has_line_length(
    path: Path, sections: tuple[str, ...], key: str = "line-length"
) -> bool:
    """Return whether a TOML table defines a line-length setting."""
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        settings: object = tomllib.load(stream)
    for section in sections:
        if not isinstance(settings, dict):
            return False
        settings = settings.get(section)
    return isinstance(settings, dict) and key in settings
