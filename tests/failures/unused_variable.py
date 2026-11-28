"""F841: a local variable that is assigned but never read."""


def calculate():
    unused_result = 42
    return 0
