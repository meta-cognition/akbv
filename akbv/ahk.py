"""Small helpers that reproduce how AutoHotkey v2 compares, rounds and replaces text.

The build port follows AKBV.ahk closely, and these keep its output identical:
AutoHotkey's "=" and InStr/StrReplace ignore case (ASCII letters only), "="
compares two numeric strings as numbers, and Round() rounds half away from zero.
"""

import math
import re

_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def lower(text):
    return str(text).translate(_ASCII_LOWER)


def as_number(value):
    """The number a string holds in AutoHotkey's eyes, or None."""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        if re.fullmatch(r"[+-]?\d+", text):
            return int(text)
        if re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", text):
            return float(text)
        if re.fullmatch(r"[+-]?0[xX][0-9a-fA-F]+", text):
            return int(text, 16)
    except ValueError:
        return None
    return None


def eq(a, b):
    """AutoHotkey's case-insensitive "=" operator."""
    na, nb = as_number(a), as_number(b)
    if na is not None and nb is not None:
        return na == nb
    return lower(a) == lower(b)


def instr(haystack, needle):
    """InStr(haystack, needle) != 0, case-insensitive."""
    return lower(needle) in lower(haystack)


def str_replace(haystack, needle, replacement):
    """StrReplace(haystack, needle, replacement): every occurrence, ASCII case-insensitive."""
    if needle == "":
        return haystack
    pattern = re.compile(re.escape(needle), re.IGNORECASE | re.ASCII)
    return pattern.sub(lambda _: replacement, haystack)


def round_half_away(value, digits=0):
    scaled = float(value) * (10 ** digits)
    rounded = math.floor(abs(scaled) + 0.5) * (1 if scaled >= 0 else -1)
    return rounded / (10 ** digits) if digits else int(rounded)


def round_str(value, digits=0):
    """The text of AutoHotkey's Round(value, digits)."""
    number = as_number(value)
    if number is None:
        number = 0
    if digits <= 0:
        return str(int(round_half_away(number)))
    return f"{round_half_away(number, digits):.{digits}f}"


def is_integer(text):
    """IsInteger(text)."""
    return isinstance(as_number(text), int) and not isinstance(text, float)


def greater_than_zero(value):
    number = as_number(value)
    return number is not None and number > 0
