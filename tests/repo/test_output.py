from iglootools.repo.clone import CloneFailure, CloneFailureKind
from iglootools.repo.output import format_clone_failure
from iglootools.services.github.client import Repository


def test_an_origin_elsewhere_names_both_repositories() -> None:
    failure = CloneFailure(
        CloneFailureKind.OTHER_ORIGIN,
        origin=Repository("someone", "nbkp"),
        expected=Repository("iglootools", "nbkp"),
    )
    assert format_clone_failure(failure) == (
        "its origin is someone/nbkp, not iglootools/nbkp"
    )
