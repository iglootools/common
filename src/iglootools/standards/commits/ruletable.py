"""
The rules `repo commits lint` checks, with the sections they enforce.

`iglootools common guidelines rule-tables` generates its table in the guidelines from
these rows.
Each note is the table's cell as written, its links' targets `({0})`, `({1})` and
so on, the rules in their order.
"""

from iglootools.foundation.rules import CodeRow, section
from iglootools.standards.commits.lint import CommitRule

COMMIT_RULE_ROWS: tuple[CodeRow, ...] = (
    CodeRow(
        (CommitRule.CONVENTIONAL_COMMIT,),
        (
            section(
                "guidelines/coding/git.md",
                "Write the subject as a Conventional Commit, and the body as the why",
            ),
        ),
        "[The subject is a Conventional Commit]({0}) of a type listed there",
    ),
    CodeRow(
        (CommitRule.UNFOLDED_FIXUP,),
        (
            section(
                "guidelines/coding/git.md",
                "Rebase and clean up before asking for review",
            ),
        ),
        "[No `fixup!`, `squash!` or `amend!` commit is left]({0})",
    ),
    CodeRow(
        (CommitRule.DOCS_PUBLISHED,),
        (
            section(
                "guidelines/coding/git.md",
                "Type a change users read as `feat:` or `fix:`, never `docs:`",
            ),
        ),
        (
            "[No `docs:` commit changes a file users read]({0}), as named by "
            "`--published GLOB` (repeat for several)"
        ),
    ),
    CodeRow(
        (CommitRule.BREAKING_BEFORE_1,),
        (
            section(
                "guidelines/coding/git.md",
                "Mark no commit as breaking before 1.0.0",
            ),
        ),
        (
            "[No `!` or `BREAKING CHANGE:` footer]({0}) while no release tag reached is"
            " 1.0.0 or later"
        ),
    ),
    CodeRow(
        (CommitRule.SUBJECT_LENGTH,),
        (
            section(
                "guidelines/coding/git.md",
                "Write the message plainly, for someone reading the log",
            ),
        ),
        "[The subject is 72 characters at most]({0})",
    ),
    CodeRow(
        (CommitRule.SUBJECT_PERIOD,),
        (
            section(
                "guidelines/coding/git.md",
                "Write the message plainly, for someone reading the log",
            ),
        ),
        "[The subject does not end with a period]({0})",
    ),
)
