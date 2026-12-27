"""F811: redefining an unused function in the same scope."""


def duplicate():
    return 1


def duplicate():
    return 2
