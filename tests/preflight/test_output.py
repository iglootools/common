from iglootools.preflight.output import format_status
from iglootools.preflight.requirements import (
    DEPENDENCIES,
    GITHUB_TOKEN,
    MISE_TOOLS,
    Result,
    Status,
)


def test_a_missing_token_names_both_variables() -> None:
    assert (
        format_status(Result(GITHUB_TOKEN, Status.NO_TOKEN_NOR_GH))
        == "no GH_TOKEN or GITHUB_TOKEN, and no gh"
    )


def test_missing_tools_and_stale_dependencies_are_listed() -> None:
    assert (
        format_status(Result(MISE_TOOLS, Status.TOOLS_MISSING, items=("a@1", "b@2")))
        == "missing a@1, b@2"
    )
    assert (
        format_status(Result(DEPENDENCIES, Status.DEPENDENCIES_STALE, items=("x", "y")))
        == "stale: x; y"
    )
