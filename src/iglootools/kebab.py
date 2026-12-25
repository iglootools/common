"""How an enum member is written outside the code, where names are kebab-case."""

from enum import StrEnum


def kebab(member: StrEnum) -> str:
    """Return *member*'s value in kebab-case, as users type it and scripts read it."""
    return member.value.replace("_", "-")
