"""Run tomllint's native file checks and emit their results as JSON."""

import json
import re
import sys
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from typing import Any

from devdull.common.constants import TEXT_ENCODING
from tomllint.main import check_file  # type: ignore[import-untyped]

_LOCATION = re.compile(r"^.+:(\d+):(\d+): error: (.+)$")


def _check(filename: str) -> dict[str, Any]:
    native = StringIO()
    try:
        with Path(filename).open("rb") as source, redirect_stderr(native):
            status = check_file(source, filename, verbose=False)
    except OSError as exc:
        return {"filename": filename, "error": str(exc)}
    except UnicodeError as exc:
        return {"filename": filename, "message": f"Invalid UTF-8: {exc}"}
    if status == 0:
        return {"filename": filename}

    message = native.getvalue().strip()
    match = _LOCATION.fullmatch(message)
    if match:
        return {
            "filename": filename,
            "message": match[3],
            "row": int(match[1]),
            "column": int(match[2]),
        }
    return {"filename": filename, "message": message or "Invalid TOML"}


def main() -> None:
    """Use the wrapper's file inventory to attribute every native result."""
    filenames = json.loads(Path(sys.argv[1]).read_text(encoding=TEXT_ENCODING))
    print(json.dumps([_check(filename) for filename in filenames]))


if __name__ == "__main__":
    main()
