"""Shared error rendering for command-backed wrappers."""

import subprocess


def subprocess_error_message(error: BaseException) -> str:
    """Retain native backend output when a subprocess invocation fails."""
    if isinstance(error, subprocess.CalledProcessError):
        details = error.stderr or error.stdout
        if details:
            return f"{error}\n{details.strip()}"
    return str(error)
