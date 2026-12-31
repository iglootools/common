from iglootools.common import output
from iglootools.common.release import plan, releasing, tagging
from iglootools.foundation.versions import parse_version
from iglootools.tools.git.worktree import FastForward, FastForwardAction


def test_a_tag_mismatch_names_both_tags() -> None:
    error = tagging.TagMismatchError("v1.33.0", "iglootools--v1.33.0")
    worded = output.format_release_failure(error)
    assert "v1.33.0" in worded
    assert "iglootools--v1.33.0" in worded


def test_a_completed_release_says_what_became_of_the_default_branch() -> None:
    outcome = releasing.Outcome(
        12,
        released=True,
        base="main",
        fast_forward=FastForward(FastForwardAction.MOVE_REF),
    )
    assert output.format_release_outcome(outcome, parse_version("1.33.0")) == (
        "released 1.33.0; fast-forwarded main"
    )


def test_the_dry_run_of_a_resumed_release_lists_only_what_is_left() -> None:
    found = plan.Plan(
        plan.PlanKind.RESUME_AFTER_PLUGIN_TAG,
        parse_version("1.33.0"),
        parse_version("1.33.0"),
        (plan.Stage.PLAIN_TAG,),
    )
    assert output.format_release_steps(found) == [
        "Resuming: iglootools--v1.33.0 exists.",
        (
            "Would tag iglootools--v1.33.0's commit v1.33.0, push it, "
            "and check both tags name it."
        ),
        "Would fast-forward the checkout's default branch, where that is safe.",
    ]


def test_a_version_not_newer_names_the_current_one() -> None:
    found = plan.Plan(
        plan.PlanKind.NOT_NEWER,
        parse_version("1.31.9"),
        parse_version("1.32.2"),
    )
    assert output.format_release_plan(found) == (
        "1.31.9 is not newer than the current 1.32.2"
    )


def test_the_dry_run_of_an_open_bump_waits_for_it_rather_than_making_another() -> None:
    found = plan.Plan(
        plan.PlanKind.RESUME_BUMP,
        parse_version("1.33.0"),
        parse_version("1.32.2"),
        (plan.Stage.BUMP,),
        pull_number=9,
    )
    assert output.format_release_steps(found)[:2] == [
        "Resuming: the bump is open in #9.",
        "Would merge it once every check has passed, then delete the branch.",
    ]
