"""E722: an exception handler catches everything without naming a type."""

try:
    int("not a number")
except:
    pass
