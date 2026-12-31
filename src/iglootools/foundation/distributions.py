"""Which import names the packages a project requires provide."""

import re
from collections.abc import Mapping, Sequence
from importlib.metadata import packages_distributions


def third_party_imports(
    requirements: Sequence[str],
    distributions: Mapping[str, list[str]] | None = None,
) -> list[str]:
    """
    Return the import names provided by the distributions *requirements* name.

    *distributions* maps import names to distribution names, as
    importlib.metadata.packages_distributions() does for the running environment.
    """
    available = packages_distributions() if distributions is None else distributions
    declared = {
        _canonical(re.split(r"[\s<>=!~;\[(@]", r, maxsplit=1)[0]) for r in requirements
    }
    return sorted(
        module
        for module, dists in available.items()
        if any(_canonical(dist) in declared for dist in dists)
    )


def _canonical(distribution: str) -> str:
    return re.sub(r"[-_.]+", "-", distribution).lower()
