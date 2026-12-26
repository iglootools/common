"""Sizes in bytes, as a person reads them."""

_UNIT = 1000
_UNITS = ("B", "kB", "MB", "GB", "TB")


def format_size(size: int) -> str:
    """
    Return *size*, in bytes, in the largest unit that leaves a number above 1: `1.2 GB`.

    A kB is 1000 bytes, as Docker and macOS count.
    """
    power = min(max(len(str(size)) - 1, 0) // 3, len(_UNITS) - 1)
    value = size / _UNIT**power
    digits = 1 if power > 0 and value < 10 else 0  # noqa: PLR2004 -- one digit before the point
    return f"{value:.{digits}f} {_UNITS[power]}"
