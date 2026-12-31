"""Word what the docs lint finds."""

from iglootools.foundation.kebab import kebab
from iglootools.standards.docs.doclint import model

_DOC_MESSAGES: dict[model.DocRule, str] = {
    model.DocRule.REQUIRED_DOC: (
        "no {subject}, which the project's shape calls for (layout.md › Write the"
        " documents the project's shape calls for)"
    ),
    model.DocRule.GUIDELINES_FORM: (
        "{subject} sits beside a directory of guidelines: move it to {expected}, so"
        " the guidelines take one form (layout.md › Keep the project's guidelines at"
        " conventional paths)"
    ),
    model.DocRule.TEMPLATE_SECTIONS: (
        "{subject!r} is missing, not one of the template's, or out of its order:"
        " expected {expected} (documents/)"
    ),
    model.DocRule.EXCEPTION_SHAPE: (
        "exception {subject!r} has no {expected!r} (documents/guidelines.md › Hold the"
        " entry file to rules and links)"
    ),
    model.DocRule.AGENTS_MD_SIZE: (
        "AGENTS.md has {subject} lines, more than {expected}: keep it a short index"
        " (documents/agents-md.md)"
    ),
    model.DocRule.AGENTS_MD_IMPORT: (
        "{subject} imports a file into every session; link to it instead"
        " (documents/agents-md.md)"
    ),
    model.DocRule.DOC_TRIO: (
        "{subject} lacks {expected} (documents/domain-architecture-internals.md)"
    ),
    model.DocRule.ADR_SHAPE: (
        "{subject!r} lacks {expected} (documents/architecture-decision-record.md)"
    ),
    model.DocRule.ADR_APPEND_ONLY: (
        "{subject!r} differs from the default branch's: supersede a decision with a new"
        " entry rather than edit it (documents/architecture-decision-record.md)"
    ),
    model.DocRule.RULE_WHY: (
        "rule {subject!r} gives no **Why:** (documents/guidelines.md › State the rule,"
        " then why, then the details)"
    ),
    model.DocRule.RULE_CHECKED: (
        "rule {subject!r} needs **Checked by:** and the tasks that check it, or **Not"
        " checked:** and one of {expected} (documents/guidelines.md › Say which check"
        " enforces the rule, or why none does)"
    ),
    model.DocRule.BROKEN_LINK: "the link to {subject} leads nowhere",
    model.DocRule.SELF_LINK: (
        "{subject} links to this repository by URL; use {expected} (layout.md)"
    ),
    model.DocRule.PLAIN_WORDS: (
        "{subject!r} is inflated wording: use a plain word, or drop it (writing.md ›"
        " Write plainly)"
    ),
    model.DocRule.INVALID_IGNORE: (
        "the ignore comment for {subject!r} names no documentation rule, or gives no"
        " reason"
    ),
}


def format_doc_finding(finding: model.DocFinding) -> str:
    """Return the line reporting *finding*, as `path:line: message [rule]`."""
    message = _DOC_MESSAGES[finding.rule].format(
        subject=finding.subject,
        expected=finding.expected,
    )
    return (
        f"{finding.path.as_posix()}:{finding.line}: {message} [{kebab(finding.rule)}]"
    )
