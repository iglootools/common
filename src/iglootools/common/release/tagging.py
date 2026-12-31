"""Tag a release both ways, and check that both tags name one commit."""

from pathlib import Path

from iglootools.common.release.events import Report, Tagged
from iglootools.common.release.plan import Stage
from iglootools.foundation.process import Run, capture
from iglootools.foundation.versions import Version
from iglootools.tools.git import local, worktree


class TagMismatchError(RuntimeError):
    """The plain tag and the plugin tag name different commits."""

    def __init__(self, plain_tag: str, plugin_tag: str) -> None:
        """Build the error from the two tags' names."""
        super().__init__(plain_tag, plugin_tag)
        self.plain_tag = plain_tag
        self.plugin_tag = plugin_tag


def tag_release(
    root: Path,
    base: str,
    version: Version,
    stages: tuple[Stage, ...],
    *,
    report: Report,
    run: Run = capture,
    make_dir_fn: worktree.MakeDirFn = worktree.make_temporary_dir,
) -> None:
    """
    Make the tags *stages* still lack, in a temporary worktree at origin's *base*.

    `claude plugin tag` tags the commit it runs on, with the version its plugin.json
    holds, so it runs on the merged bump; the worktree is removed afterwards.
    """
    if not {Stage.PLUGIN_TAG, Stage.PLAIN_TAG} & set(stages):
        return
    with worktree.worktree_at_base(
        root,
        base,
        name="release-tags",
        run=run,
        make_dir_fn=make_dir_fn,
    ) as work:
        if Stage.PLUGIN_TAG in stages:
            plugin_tag(work, run=run)
        if Stage.PLAIN_TAG in stages:
            plain_tag(work, version, report=report, run=run)


def plugin_tag(root: Path, *, run: Run) -> None:
    """
    Validate the plugin and tag it with `claude plugin tag --push`, in *root*.

    Raises GitStepError with claude's message when either command fails.
    """
    for command in (
        ["claude", "plugin", "validate", "."],
        ["claude", "plugin", "tag", "--push", "-m", "Release %s"],
    ):
        result = run(command, root)
        if result.returncode != 0:
            raise local.GitStepError(
                local.GitStepFailureKind.COMMAND_FAILED,
                command,
                result.stderr.strip() or result.stdout.strip(),
            )


def plain_tag(root: Path, version: Version, *, report: Report, run: Run) -> None:
    """
    Tag the plugin tag's commit v<version>, push it, and check both name one commit.

    Raises TagMismatchError when they name different commits.
    """
    plugin_tag = version.plugin_tag
    plain_tag = version.tag
    local.git(root, "fetch", "-q", "--tags", run=run)
    local.git(
        root,
        "tag",
        "-a",
        plain_tag,
        "-m",
        f"Release {version}",
        f"{plugin_tag}^{{}}",
        run=run,
    )
    local.git(root, "push", "-q", "origin", plain_tag, run=run)
    commits = {
        local.git(root, "rev-parse", ref, run=run).strip()
        for ref in (f"{plain_tag}^{{}}", f"{plugin_tag}^{{}}")
    }
    if len(commits) != 1:
        raise TagMismatchError(plain_tag, plugin_tag)
    report(Tagged(plugin_tag, plain_tag))
