"""
Check a project's Markdown against every rule, less what its comments silence.

A finding is silenced by an HTML comment naming the rule and the reason, at the end of
the line it is reported at or alone on the line above
(iglootools.foundation.ignorecomments):

    <!-- iglootools: ignore=rule-why the section describes a kind, not a rule -->
"""

from pathlib import Path

from iglootools.foundation import ignorecomments
from iglootools.standards.docs.doclint.decisionlog import check_adr
from iglootools.standards.docs.doclint.links import check_links
from iglootools.standards.docs.doclint.model import (
    DocFinding,
    DocRule,
    Docs,
)
from iglootools.standards.docs.doclint.plainwords import check_plain_words
from iglootools.standards.docs.doclint.required import (
    check_guidelines_form,
    check_required,
    check_trio,
)
from iglootools.standards.docs.doclint.rulesections import (
    check_rule_checked,
    check_rule_why,
)
from iglootools.standards.docs.doclint.templates import (
    check_agents_md,
    check_contributing,
    check_entry_file,
    check_testing,
)
from iglootools.standards.docs.toc import outside_fences


def check_docs(docs: Docs) -> list[DocFinding]:
    """Return what *docs* breaks, less the findings its comments silence."""
    findings = [
        *check_required(docs),
        *check_guidelines_form(docs),
        *check_agents_md(docs),
        *check_contributing(docs),
        *check_entry_file(docs),
        *check_testing(docs),
        *check_trio(docs),
        *check_adr(docs),
        *check_rule_why(docs),
        *check_rule_checked(docs),
        *check_links(docs),
        *check_plain_words(docs),
    ]
    known = set(DocRule)
    ignores = {
        path: ignorecomments.find(outside_fences(text.splitlines()))
        for path, text in docs.files.items()
    }
    return [
        *(
            finding
            for finding in findings
            if not ignorecomments.silences(
                ignores.get(finding.path.as_posix(), []),
                finding.rule,
                finding.line,
                known,
            )
        ),
        *(
            DocFinding(Path(path), ignore.line, DocRule.INVALID_IGNORE, ignore.rule)
            for path, found in ignores.items()
            for ignore in ignorecomments.invalid(found, known)
        ),
    ]
