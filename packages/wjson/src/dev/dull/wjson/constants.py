"""JSON validation defaults and diagnostic identities."""

DEFAULT_REPORT = "TEST-wjson.xml"
DUPLICATE_POLICIES = ("warn", "error", "allow")
DEFAULT_DUPLICATE_POLICY = "warn"
DUPLICATE_CODE = "duplicate-key"
SYNTAX_CODE = "json-syntax"
CONSTANT_CODE = "json-constant"
ENCODING_CODE = "json-encoding"
JSON_ENCODING = "utf-8-sig"
IGNORED_DIRECTORIES = frozenset({".git", ".venv", ".terraform", "__pycache__"})
NON_JSON_CONSTANTS = frozenset({"NaN", "Infinity", "-Infinity"})
