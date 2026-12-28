"""Validate with stdlib json, then locate duplicate keys in valid token streams."""

import json
import re
from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devdull.common.pytest import ScanPhase
from devdull.pytest import FileScanResult
from devdull.wjson.constants import (
    CONSTANT_CODE,
    DUPLICATE_CODE,
    ENCODING_CODE,
    JSON_ENCODING,
    NON_JSON_CONSTANTS,
    SYNTAX_CODE,
    DuplicateKeyPolicy,
)
from devdull.wjson.discovery import discover

# Strings are consumed whole so braces, colons and constant names inside them
# cannot be mistaken for structure. json.loads validates the grammar first.
TOKENS = re.compile(r'"(?:[^"\\]|\\.)*"|[{}\[\]]|NaN|-?Infinity')
KEY_SEPARATOR = re.compile(r"\s*:")


@dataclass
class JsonSource:
    """Map diagnostic character offsets to exact source lines and columns."""

    path: Path
    text: str
    line_starts: list[int] = field(init=False)

    def __post_init__(self) -> None:
        self.line_starts = [0, *(match.end() for match in re.finditer("\n", self.text))]

    def location(self, offset: int) -> dict[str, int]:
        """Return a one-based character location, including Unicode correctly."""
        line = bisect_right(self.line_starts, offset)
        return {"row": line, "column": offset - self.line_starts[line - 1] + 1}

    def diagnostic(self, code: str, message: str, offset: int) -> dict[str, Any]:
        """Build a diagnostic using the suite's shared data contract."""
        return {
            "filename": str(self.path),
            "code": code,
            "message": message,
            "location": self.location(offset),
            "severity": "error",
        }


def scan(paths: list[str], duplicate_keys: str, result: FileScanResult) -> None:
    """Validate every discovered file and retain warning/failure distinctions."""
    with result.operation(ScanPhase.DISCOVERY, "Select JSON files recursively"):
        files = discover(paths)
    result.files = [str(path) for path in files]
    try:
        policy = DuplicateKeyPolicy(duplicate_keys)
    except ValueError as exc:
        raise ValueError(f"Unknown duplicate-key policy: {duplicate_keys}") from exc
    with result.operation(
        ScanPhase.VALIDATION, "Validate each file with Python's json parser"
    ):
        for path in files:
            for diagnostic in _validate(path):
                if diagnostic["code"] == DUPLICATE_CODE:
                    _record_duplicate(diagnostic, policy, result)
                else:
                    result.diagnostics.append(diagnostic)
            result.completed_files.add(str(path))


def _record_duplicate(
    diagnostic: dict[str, Any], policy: DuplicateKeyPolicy, result: FileScanResult
) -> None:
    diagnostic["policy"] = policy.value
    if policy is DuplicateKeyPolicy.ERROR:
        result.diagnostics.append(diagnostic)
        return
    diagnostic["severity"] = "warning"
    if policy is DuplicateKeyPolicy.ALLOW:
        diagnostic["check_status"] = "skipped"
        diagnostic["message"] = (
            "Duplicate-key enforcement skipped (--duplicate-keys allow). "
            + diagnostic["message"]
        )
    result.warnings.append(diagnostic)


def _validate(path: Path) -> Iterator[dict[str, Any]]:
    try:
        text = path.read_text(encoding=JSON_ENCODING)
    except UnicodeDecodeError as exc:
        prefix = exc.object[: exc.start].decode(JSON_ENCODING, errors="replace")
        source = JsonSource(path, prefix)
        yield source.diagnostic(
            ENCODING_CODE, f"Expected UTF-8 JSON: {exc}", len(prefix)
        )
        return
    try:
        needs_locations = _needs_token_inspection(text)
    except json.JSONDecodeError as exc:
        yield JsonSource(path, text).diagnostic(SYNTAX_CODE, exc.msg, exc.pos)
        return
    except RecursionError as exc:
        raise ValueError(f"JSON decoder nesting capacity exceeded: {path}") from exc
    if needs_locations:
        yield from _inspect_tokens(JsonSource(path, text))


def _needs_token_inspection(text: str) -> bool:
    """Validate once and record whether a finding needs exact source offsets."""
    needs_locations = False

    def check_object(pairs: list[tuple[str, Any]]) -> None:
        nonlocal needs_locations
        needs_locations = needs_locations or len(dict(pairs)) != len(pairs)

    def check_constant(_value: str) -> None:
        nonlocal needs_locations
        needs_locations = True

    # The hooks discard object values after validation. Keep numeric literals
    # as strings so conversion limits never change which JSON syntax is valid.
    json.loads(
        text,
        object_pairs_hook=check_object,
        parse_constant=check_constant,
        parse_int=str,
        parse_float=str,
    )
    return needs_locations


def _inspect_tokens(source: JsonSource) -> Iterator[dict[str, Any]]:
    scopes: list[dict[str, int] | None] = []
    for token in TOKENS.finditer(source.text):
        value = token.group()
        if value in ("{", "["):
            scopes.append({} if value == "{" else None)
        elif value in ("}", "]"):
            scopes.pop()
        elif value in NON_JSON_CONSTANTS:
            yield source.diagnostic(
                CONSTANT_CODE, f"{value} is not a valid JSON value.", token.start()
            )
        elif KEY_SEPARATOR.match(source.text, token.end()):
            scope = scopes[-1]
            if scope is not None:
                yield from _check_key(source, token, scope)


def _check_key(
    source: JsonSource, token: re.Match[str], scope: dict[str, int]
) -> Iterator[dict[str, Any]]:
    raw_key = token.group()
    key: str = json.loads(raw_key) if "\\" in raw_key else raw_key[1:-1]
    offset = token.start()
    first_offset = scope.setdefault(key, offset)
    if first_offset != offset:
        first = source.location(first_offset)
        quoted = json.dumps(key, ensure_ascii=True)
        message = (
            f"{quoted} repeated; first defined at {first['row']}:{first['column']}. "
            "Remove or rename the duplicate key."
        )
        diagnostic = source.diagnostic(DUPLICATE_CODE, message, offset)
        diagnostic.update(key=key, first_location=first)
        yield diagnostic
