"""The `iglootools common guidelines checked-by` command."""

from typing import Annotated

import typer

from iglootools.cliwiring.console import say, warn
from iglootools.cliwiring.epilog import rules_epilog
from iglootools.cliwiring.invocation import invocation
from iglootools.common.cli.app import guidelines
from iglootools.common.guidelines import checkedby, enforcers
from iglootools.foundation import rules
from iglootools.standards.docs.doclint import model
from iglootools.tools.git.local import git


@guidelines.command("checked-by", epilog=rules_epilog(rules.SAY_WHICH_CHECK))
def checked_by_cmd(
    ctx: typer.Context,
    *,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Exit 1 when a rule's paragraph is out of date; change nothing.",
        ),
    ] = False,
) -> None:
    """
    Name the checks enforcing each rule of common's guidelines (in common only).

    Writes each rule's check line, after its **Why:**: **Checked by:** and the tasks
    of the checks that declare they enforce it (CHECK_RULES, for a lint and a
    generator's, and the rows of the rule-level checks), then the **Not checked:**
    kind the rule gave, which is written by hand.
    """
    root = invocation(ctx).root
    docs = model.read_docs(
        root,
        git(root, "ls-files").splitlines(),
        is_common=True,
        repository=None,
        adr_on_default_branch=None,
    )
    stale = {
        path: text
        for path, text in checkedby.regenerate(docs, enforcers.enforcers()).items()
        if text != docs.files[path]
    }
    match check, bool(stale):
        case _, False:
            say("Every rule's Checked by paragraph is up to date.")
        case True, True:
            for path in sorted(stale):
                warn(f"{path}: a rule's Checked by paragraph is out of date.")
            warn("Run `iglootools common guidelines checked-by` to regenerate them.")
            raise typer.Exit(1)
        case False, True:
            for path, text in sorted(stale.items()):
                (root / path).write_text(text, encoding="utf-8")
                say(f"Updated the Checked by paragraphs in {path}.")
