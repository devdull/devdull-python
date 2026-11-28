"""F401, F821 and F841: multiple diagnostics must share one failed file case."""

import os
import sys


def calculate():
    unused_result = 42
    return missing_value
