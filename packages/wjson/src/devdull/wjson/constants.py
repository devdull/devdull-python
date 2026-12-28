"""JSON validation defaults and diagnostic identities."""

from enum import StrEnum, auto


class DuplicateKeyPolicy(StrEnum):
    """How Wjson handles duplicate object keys."""

    WARN = auto()
    ERROR = auto()
    ALLOW = auto()


DEFAULT_REPORT = "TEST-wjson.xml"
DEFAULT_DUPLICATE_POLICY = DuplicateKeyPolicy.WARN
DUPLICATE_CODE = "duplicate-key"
SYNTAX_CODE = "json-syntax"
CONSTANT_CODE = "json-constant"
ENCODING_CODE = "json-encoding"
JSON_ENCODING = "utf-8-sig"
IGNORED_DIRECTORIES = frozenset({".git", ".venv", ".terraform", "__pycache__"})
NON_JSON_CONSTANTS = frozenset({"NaN", "Infinity", "-Infinity"})
