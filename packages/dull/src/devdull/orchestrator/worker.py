"""Invoke one wrapper with default arguments in an isolated child process."""

import sys
import traceback
from importlib.metadata import EntryPoint
from typing import Callable, cast


def main() -> int:
    """Load the registered callable using this interpreter and preserve its status."""
    target, name, *arguments = sys.argv[1:]
    try:
        entry = EntryPoint(name=name, value=target, group="console_scripts").load()
        if not callable(entry):
            raise TypeError(f"Tool entry point is not callable: {target}")
        sys.argv = [name, *arguments]
        result = cast(Callable[[list[str]], int], entry)(arguments)
        if not isinstance(result, int):
            raise TypeError(f"Tool must return an integer exit code: {target}")
        return result
    # A crashed plugin is an execution error, rather than a lint finding (1).
    except Exception:  # pylint: disable=broad-exception-caught
        traceback.print_exc()
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
