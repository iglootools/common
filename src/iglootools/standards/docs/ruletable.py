"""
The rules `repo docs lint` checks, with the sections they enforce.

`iglootools common guidelines rule-tables` generates its table in the guidelines from
these rows.
Each note is the table's cell as written, its links' targets `({0})`, `({1})` and
so on, the rules in their order.
"""

from iglootools.foundation.rules import CodeRow, section
from iglootools.standards.docs.doclint.model import DocRule

DOC_RULE_ROWS: tuple[CodeRow, ...] = (
    CodeRow(
        (DocRule.REQUIRED_DOC,),
        (
            section(
                "guidelines/documentation/layout.md",
                "Write the documents the project's shape calls for, one name per role",
            ),
        ),
        (
            "the documents every project has: `README.md`, `CONTRIBUTING.md`, "
            "`AGENTS.md`, `docs/setup-development-environment.md`, "
            "`docs/building-and-testing.md`, the guidelines entry file, "
            "`docs/releasing-and-publishing.md` where a `release.yml` or `publish.yml` "
            "releases, `docs/guidelines/testing.md` where git tracks a test file, "
            "`docs/cli-reference.md` where a Python project installs a command, and "
            "`docs/architecture.md` where it has more than one module "
            "([Write the documents the project's shape calls for]({0}))"
        ),
    ),
    CodeRow(
        (DocRule.GUIDELINES_FORM,),
        (
            section(
                "guidelines/documentation/layout.md",
                "Keep the project's guidelines at conventional paths",
            ),
        ),
        (
            "no `guidelines.md` beside a `guidelines/` directory, in `docs/` or a "
            "subsystem ([Keep the project's guidelines at conventional paths]({0}))"
        ),
    ),
    CodeRow(
        (DocRule.TEMPLATE_SECTIONS,),
        (
            section(
                "guidelines/documentation/documents/agents-md.md",
                "Keep `AGENTS.md` a short index",
            ),
            section(
                "guidelines/documentation/documents/guidelines.md",
                "Hold the entry file to rules and links, in the template's order",
            ),
            section(
                "guidelines/documentation/documents/testing.md",
                "Hold it to the template's sections, in order",
            ),
        ),
        (
            "`AGENTS.md`'s three sections, `CONTRIBUTING.md`'s Guidelines, the "
            "guidelines entry file's sections and the testing strategy's, each in its "
            "template's order, and the entry file's link to the testing strategy "
            "([documents/agents-md.md]({0}), [documents/guidelines.md]({1}), "
            "[documents/testing.md]({2}))"
        ),
    ),
    CodeRow(
        (DocRule.EXCEPTION_SHAPE,),
        (
            section(
                "guidelines/applying-the-guidelines.md",
                "Write each departure, and its reason, where a reader will hit it",
            ),
            section(
                "guidelines/applying-the-guidelines.md",
                "Name the condition that retires it",
            ),
        ),
        (
            "each exception's `Overrides [...]`, `**Why:**` and `**Retires when:**` or "
            "`**Never retires:**` ([Write each departure]({0}), [Name the condition "
            "that retires it]({1}))"
        ),
    ),
    CodeRow(
        (
            DocRule.AGENTS_MD_SIZE,
            DocRule.AGENTS_MD_IMPORT,
        ),
        (
            section(
                "guidelines/documentation/documents/agents-md.md",
                "Keep `AGENTS.md` a short index",
            ),
        ),
        (
            "`AGENTS.md` under 80 lines, and no `@path` import "
            "([documents/agents-md.md]({0}))"
        ),
    ),
    CodeRow(
        (DocRule.DOC_TRIO,),
        (
            section(
                "guidelines/documentation/documents/domain-architecture-internals.md",
                "Link the other two from the opening",
            ),
            section(
                "guidelines/documentation/documents/domain-architecture-internals.md",
                "End with a glossary every other document draws on",
            ),
        ),
        (
            "`domain.md`, `architecture.md` and `internals.md` link each other from "
            "their opening, and `domain.md` ends with its glossary ([Link the other two"
            " from the opening]({0}), [End with a glossary every other document draws "
            "on]({1}))"
        ),
    ),
    CodeRow(
        (
            DocRule.ADR_SHAPE,
            DocRule.ADR_APPEND_ONLY,
        ),
        (
            section(
                "guidelines/documentation/documents/architecture-decision-record.md",
                "Record architectural decisions in an append-only log",
            ),
        ),
        (
            "each decision numbered in order, with its date, status, Context, Decision "
            "and Consequences, and none on the default branch edited but for its status"
            " and its links' targets ([documents/architecture-decision-record.md]({0}))"
        ),
    ),
    CodeRow(
        (DocRule.RULE_WHY,),
        (
            section(
                "guidelines/documentation/documents/guidelines.md",
                "State the rule, then why, then the details",
            ),
        ),
        (
            "each rule of a guidelines file gives its `**Why:**`, a heading with "
            "headings under it being a group unless it gives one itself; in the entry "
            "file and the testing strategy, only the `###` headings under "
            "`## Exceptions` and `## Rules` are rules ([documents/guidelines.md]({0}))"
        ),
    ),
    CodeRow(
        (DocRule.RULE_CHECKED,),
        (
            section(
                "guidelines/documentation/documents/guidelines.md",
                "Say which check enforces the rule, or why none does",
            ),
        ),
        (
            "each rule of a guidelines file names the tasks of the checks that "
            "enforce it after `**Checked by:**`, the kind of reason none does after "
            "`**Not checked:**`, or both ([documents/guidelines.md]({0}))"
        ),
    ),
    CodeRow(
        (
            DocRule.BROKEN_LINK,
            DocRule.SELF_LINK,
        ),
        (
            section(
                "guidelines/documentation/layout.md",
                "Split `README.md`, `CONTRIBUTING.md` and `docs/` by reader",
            ),
        ),
        (
            "every relative link leads to a tracked file and, with an anchor, to one of"
            " its headings; and no document but the README links to its own repository "
            "by URL ([Split `README.md`, `CONTRIBUTING.md` and `docs/` by reader]({0}))"
        ),
    ),
    CodeRow(
        (DocRule.PLAIN_WORDS,),
        (
            section(
                "guidelines/documentation/writing.md",
                "Write plainly, in short sentences and common words",
            ),
        ),
        (
            "no inflated word or phrase from the list in [writing.md › Write "
            "plainly]({0}), outside code, comments and link targets"
        ),
    ),
)
