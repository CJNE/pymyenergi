"""Values of myenergi replies in the types the library promises.

The API is undocumented, so a value may arrive in another type. Each function
converts what means the same and returns None for anything else.
"""

import math
from typing import Any


def as_int(value: Any) -> int | None:
    """A whole number, also sent as 5.0 or "5"."""
    # A bool counts as an int in Python, but is not a number here
    if isinstance(value, bool):
        return None
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    if not isinstance(value, (int, str)):
        return None
    try:
        return int(value)
    except ValueError:
        return None


def as_float(value: Any) -> float | None:
    """A finite number, also sent as text."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        number = float(value)
    except (ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def as_str(value: Any) -> str | None:
    """A text."""
    return value if isinstance(value, str) else None


def as_bool(value: Any) -> bool | None:
    """True or False, also sent as 1, 0, "True" or "False"."""
    if isinstance(value, str):
        return {"true": True, "false": False}.get(value.lower())
    if value in (0, 1):
        return bool(value)
    return None


def shown(value: object, unit: str = "") -> str:
    """A value with its unit for people to read, "unknown" for None."""
    return "unknown" if value is None else f"{value}{unit}"
