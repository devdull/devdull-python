"""Discover and inspect top-level text files without changing them."""

from pathlib import Path

from devdull.common.constants import TEXT_ENCODING
from devdull.pytest import FileScanResult

FINAL_NEWLINE_CODE = "LINEEND001"


def discover(directory: Path) -> list[Path]:
    """Return visible, regular `.txt` files in deterministic order."""
    return sorted(
        path
        for path in directory.glob("*.txt")
        if not path.name.startswith(".") and not path.is_symlink() and path.is_file()
    )


def scan(
    directory: Path, result: FileScanResult, selected: list[Path] | None = None
) -> None:
    """Check each discovered UTF-8 file and record its completion."""
    with result.operation("discover", "List top-level, visible .txt files"):
        files = selected if selected is not None else discover(directory)
    result.files.extend(str(path.resolve()) for path in files)

    with result.operation("check", "Check UTF-8 text for a final newline"):
        for path in files:
            try:
                text = path.read_text(encoding=TEXT_ENCODING)
            except UnicodeDecodeError as exc:
                raise ValueError(f"{path}: expected UTF-8 text: {exc}") from exc
            except OSError as exc:
                raise ValueError(f"{path}: cannot read file: {exc}") from exc
            if text and not text.endswith("\n"):
                result.diagnostics.append(
                    {
                        "filename": str(path.resolve()),
                        "code": FINAL_NEWLINE_CODE,
                        "message": "Add a newline at the end of the file",
                        "location": {
                            "row": text.count("\n") + 1,
                            "column": len(text.rsplit("\n", 1)[-1]) + 1,
                        },
                    }
                )
            result.completed_files.add(str(path.resolve()))
