from dataclasses import replace
from pathlib import Path
from textwrap import dedent

from iglootools.projectfacts.shipped import Shipped
from iglootools.standards.docs.doclint.check import check_docs
from iglootools.standards.docs.doclint.model import DocRule, Docs, read_docs

AGENTS = """\
    # AGENTS.md

    Demo does one thing.

    ## Commands

    - `mise run preflight-quick` before each commit.

    ## Guidelines

    Read [docs/guidelines.md](docs/guidelines.md).

    ## Where things are

    [CONTRIBUTING.md](CONTRIBUTING.md) indexes every document.
    """

CONTRIBUTING = """\
    # Contributing

    ## Getting started

    [Setup](docs/setup-development-environment.md).

    ## Guidelines

    [Guidelines](docs/guidelines.md#rules).

    ## Reference

    [Building](docs/building-and-testing.md).
    """

GUIDELINES = """\
    # Project-Specific Guidelines

    ## Exceptions

    ### Keep the timeouts in seconds

    Overrides
    [general.md › Naming](https://github.com/iglootools/common/blob/main/x.md#naming):
    the keys are seconds.

    **Why:** they mirror OpenSSH's.

    **Retires when:** a release accepts units.

    ## Rules

    ### Mirror a change to run in sh

    A change to `run` is mirrored in `sh`.

    **Why:** both are the same backup.

    **Not checked:** judgement.
    """

ADR = """\
    # Architecture Decision Record

    ## ADR-001 — Keep pyright

    **Date:** 2026-11-21 **Status:** Accepted

    ### Context

    Some, as [python.md](https://example.com/python.md#seams) says.

    ### Decision

    Keep it.

    ### Consequences

    None.
    """


def _docs(**files: str | None) -> Docs:
    """Return a compliant project's Markdown, with *files* replaced or removed."""
    contents: dict[str, str | None] = {
        "README.md": "# Demo\n\nSee [CONTRIBUTING.md](CONTRIBUTING.md).\n",
        "AGENTS.md": AGENTS,
        "CONTRIBUTING.md": CONTRIBUTING,
        "docs/guidelines.md": GUIDELINES,
        "docs/setup-development-environment.md": "# Setup\n",
        "docs/building-and-testing.md": "# Building and Testing\n",
    }
    contents.update(files)
    present = {
        name: dedent(text) for name, text in contents.items() if text is not None
    }
    return Docs(
        files={n: t for n, t in present.items() if n.endswith(".md")},
        tracked=frozenset(present),
        repository="iglootools/demo",
    )


def _rules(docs: Docs) -> list[DocRule]:
    return [finding.rule for finding in check_docs(docs)]


def test_a_compliant_project_has_no_findings() -> None:
    assert _rules(_docs()) == []


class TestRequired:
    def test_a_missing_contributing_is_reported(self) -> None:
        assert DocRule.REQUIRED_DOC in _rules(_docs(**{"CONTRIBUTING.md": None}))

    def test_a_project_that_releases_needs_its_releasing_document(self) -> None:
        docs = _docs(**{".github/workflows/release.yml": "name: release\n"})
        assert _rules(docs) == [DocRule.REQUIRED_DOC]

    def test_a_project_that_ships_a_command_needs_its_reference(self) -> None:
        docs = replace(_docs(), shipped=Shipped(commands=("demo",)))
        assert [(f.rule, f.subject) for f in check_docs(docs)] == [
            (DocRule.REQUIRED_DOC, "docs/cli-reference.md"),
        ]

    def test_common_lists_its_commands_in_the_guidelines(self) -> None:
        docs = replace(_docs(), is_common=True, shipped=Shipped(commands=("demo",)))
        assert DocRule.REQUIRED_DOC not in _rules(docs)

    def test_a_project_with_several_modules_needs_its_architecture(self) -> None:
        one = replace(_docs(), shipped=Shipped(modules=("demo/cli.py",)))
        assert _rules(one) == []
        two = replace(_docs(), shipped=Shipped(modules=("demo/cli.py", "demo/run.py")))
        assert [(f.rule, f.subject) for f in check_docs(two)] == [
            (DocRule.REQUIRED_DOC, "docs/architecture.md"),
        ]

    def test_a_document_the_settings_place_elsewhere_is_found(self) -> None:
        docs = replace(
            _docs(**{"docs/commands.md": "# Commands\n"}),
            shipped=Shipped(commands=("demo",)),
            cli_reference="docs/commands.md",
        )
        assert _rules(docs) == []

    def test_common_keeps_its_guidelines_elsewhere(self) -> None:
        docs = _docs(**{"docs/guidelines.md": None})
        common = Docs(docs.files, docs.tracked, is_common=True)
        assert DocRule.REQUIRED_DOC not in _rules(common)


class TestTemplates:
    def test_agents_md_out_of_order_is_reported(self) -> None:
        agents = AGENTS.replace("## Commands", "## Moved").replace(
            "## Where things are",
            "## Where things are\n\n    ## Commands",
        )
        assert DocRule.TEMPLATE_SECTIONS in _rules(_docs(**{"AGENTS.md": agents}))

    def test_a_long_agents_md_is_reported(self) -> None:
        agents = AGENTS + "    - a line\n" * 80
        assert _rules(_docs(**{"AGENTS.md": agents})) == [DocRule.AGENTS_MD_SIZE]

    def test_an_import_is_reported_and_a_path_in_backticks_is_not(self) -> None:
        agents = AGENTS + "\n    See @docs/usage.md, not `@docs/usage.md`.\n"
        assert _rules(_docs(**{"AGENTS.md": agents})) == [DocRule.AGENTS_MD_IMPORT]

    def test_contributing_without_guidelines_is_reported(self) -> None:
        contributing = CONTRIBUTING.replace("## Guidelines", "## Rules to follow")
        assert _rules(_docs(**{"CONTRIBUTING.md": contributing})) == [
            DocRule.TEMPLATE_SECTIONS,
        ]

    def test_an_entry_section_of_its_own_is_reported(self) -> None:
        guidelines = GUIDELINES.replace("## Rules", "## Rules\n\n    ## Project rules")
        assert _rules(_docs(**{"docs/guidelines.md": guidelines})) == [
            DocRule.TEMPLATE_SECTIONS,
        ]

    def test_an_exception_that_never_says_when_it_retires_is_reported(self) -> None:
        guidelines = GUIDELINES.replace(
            "**Retires when:** a release accepts units.",
            "",
        )
        assert _rules(_docs(**{"docs/guidelines.md": guidelines})) == [
            DocRule.EXCEPTION_SHAPE,
        ]


class TestGuidelinesForm:
    def test_an_entry_file_beside_a_directory_of_guidelines_is_reported(self) -> None:
        findings = check_docs(_docs(**{"docs/guidelines/cli.md": "# CLI\n"}))
        assert [(f.path.as_posix(), f.rule, f.expected) for f in findings] == [
            ("docs/guidelines.md", DocRule.GUIDELINES_FORM, ENTRY_DIR),
        ]

    def test_a_module_s_guidelines_take_one_form_too(self) -> None:
        findings = check_docs(
            _docs(
                **{
                    "src/store/guidelines.md": GUIDELINES,
                    "src/store/guidelines/schema.md": GUIDELINES,
                },
            ),
        )
        assert [(f.path.as_posix(), f.rule) for f in findings] == [
            ("src/store/guidelines.md", DocRule.GUIDELINES_FORM),
        ]

    def test_a_single_file_or_a_directory_alone_passes(self) -> None:
        assert _rules(_docs(**{"src/store/guidelines.md": GUIDELINES})) == []
        assert _rules(_docs(**_with_strategy())) == []


class TestTrio:
    def test_documents_that_do_not_link_each_other_are_reported(self) -> None:
        docs = _docs(
            **{
                "docs/domain.md": "# Domain\n\nSee internals.md.\n\n## Glossary\n",
                "docs/internals.md": "# Internals\n\nSee domain.md.\n\n## Why\n",
                "docs/architecture.md": "# Architecture\n\nAlone.\n",
            },
        )
        assert _rules(docs).count(DocRule.DOC_TRIO) == 4

    def test_a_domain_that_does_not_end_with_its_glossary_is_reported(self) -> None:
        docs = _docs(**{"docs/domain.md": "# Domain\n\n## Glossary\n\n## Later\n"})
        assert _rules(docs) == [DocRule.DOC_TRIO]


TESTING = """\
    # Testing

    ## Suites

    | Suite | Task |
    |---|---|
    | Unit | `test-unit` |

    ## Rules

    ### Keep real rsync out of the unit tests

    Unit tests run rsync against a fake.

    **Why:** the unit suite then runs anywhere.

    **Not checked:** judgement.

    ## Patches

    | File | What it replaces | Category | Why | Retires when |
    |---|---|---|---|---|
    """

LINKED = GUIDELINES.replace(
    "## Exceptions",
    "## Area conventions\n\n    [testing.md](testing.md)\n\n    ## Exceptions",
)
ENTRY_DIR = "docs/guidelines/README.md"
"""The entry file once the guidelines are a directory."""


def _directory(entry: str = GUIDELINES, **files: str) -> dict[str, str | None]:
    """Return the files of guidelines that are a directory, entered by *entry*."""
    return {
        "AGENTS.md": AGENTS.replace("docs/guidelines.md", ENTRY_DIR),
        "CONTRIBUTING.md": CONTRIBUTING.replace("docs/guidelines.md", ENTRY_DIR),
        "docs/guidelines.md": None,
        ENTRY_DIR: entry,
        **files,
    }


def _with_strategy(
    testing: str = TESTING,
    entry: str = LINKED,
) -> dict[str, str | None]:
    """Return the files of guidelines that are a directory holding *testing*."""
    return _directory(entry, **{"docs/guidelines/testing.md": testing})


class TestTesting:
    def test_a_project_with_tests_needs_its_testing_strategy(self) -> None:
        for test_file in (
            "tests/test_core.py",
            "scripts/index/test/annie.test.ts",
            "app/utils/notes.spec.ts",
        ):
            findings = check_docs(_docs(**{test_file: "x"}))
            assert [(f.rule, f.subject) for f in findings] == [
                (DocRule.REQUIRED_DOC, "docs/guidelines/testing.md"),
            ]

    def test_a_linked_strategy_in_the_template_s_order_passes(self) -> None:
        docs = _docs(**{"tests/test_core.py": "x", **_with_strategy()})
        assert _rules(docs) == []

    def test_an_unknown_or_misplaced_section_is_reported(self) -> None:
        testing = TESTING.replace("## Suites", "## Notes").replace(
            "## Patches",
            "## Building blocks",
        )
        docs = _docs(**_with_strategy(testing))
        assert [f.subject for f in check_docs(docs)] == ["Notes", "Building blocks"]

    def test_an_entry_file_that_does_not_link_it_is_reported(self) -> None:
        findings = check_docs(_docs(**_with_strategy(entry=GUIDELINES)))
        assert [(f.path.as_posix(), f.rule) for f in findings] == [
            (ENTRY_DIR, DocRule.TEMPLATE_SECTIONS),
        ]

    def test_only_its_rules_need_a_why(self) -> None:
        testing = TESTING.replace("**Why:** the unit suite then runs anywhere.", "")
        docs = _docs(**_with_strategy(testing))
        assert [f.subject for f in check_docs(docs)] == [
            "Keep real rsync out of the unit tests",
        ]

    def test_the_entry_file_no_longer_holds_the_tests(self) -> None:
        guidelines = GUIDELINES + "\n    ## Tests\n\n    The patches.\n"
        findings = check_docs(_docs(**{"docs/guidelines.md": guidelines}))
        assert [(f.rule, f.subject) for f in findings] == [
            (DocRule.TEMPLATE_SECTIONS, "Tests"),
        ]


class TestAdr:
    def test_a_complete_log_passes(self) -> None:
        assert _rules(_docs(**{"docs/architecture-decision-record.md": ADR})) == []

    def test_a_skipped_number_and_a_missing_section_are_reported(self) -> None:
        log = ADR.replace("ADR-001", "ADR-002").replace("### Consequences", "### Then")
        assert _rules(_docs(**{"docs/architecture-decision-record.md": log})) == [
            DocRule.ADR_SHAPE,
            DocRule.ADR_SHAPE,
        ]

    def test_an_edited_entry_is_reported_but_a_new_status_is_not(self) -> None:
        docs = _docs(**{"docs/architecture-decision-record.md": ADR})
        before = dedent(ADR)
        superseded = Docs(
            {
                **docs.files,
                "docs/architecture-decision-record.md": before.replace(
                    "Status:** Accepted",
                    "Status:** Accepted — superseded by ADR-002",
                ),
            },
            docs.tracked,
            adr_on_default_branch=before,
        )
        assert _rules(superseded) == []
        edited = Docs(
            {
                **docs.files,
                "docs/architecture-decision-record.md": before.replace(
                    "Keep it.",
                    "Drop it.",
                ),
            },
            docs.tracked,
            adr_on_default_branch=before,
        )
        assert _rules(edited) == [DocRule.ADR_APPEND_ONLY]

    def test_a_moved_link_target_is_not_an_edit(self) -> None:
        before = dedent(ADR)
        moved = before.replace("/python.md#seams", "/testing.md#seams")
        reworded = before.replace("[python.md](", "[the seams](")
        docs = _docs(**{"docs/architecture-decision-record.md": ADR})

        def on_branch(text: str) -> Docs:
            return Docs(
                {**docs.files, "docs/architecture-decision-record.md": text},
                docs.tracked,
                adr_on_default_branch=before,
            )

        assert DocRule.ADR_APPEND_ONLY not in _rules(on_branch(moved))
        assert DocRule.ADR_APPEND_ONLY in _rules(on_branch(reworded))


class TestRuleWhy:
    def test_a_rule_without_its_why_is_reported(self) -> None:
        guidelines = GUIDELINES.replace("**Why:** both are the same backup.", "")
        assert _rules(_docs(**{"docs/guidelines.md": guidelines})) == [
            DocRule.RULE_WHY,
        ]

    def test_a_rationale_and_a_group_heading_need_none(self) -> None:
        area = """\
            # CLI

            ## Commands

            ### Name a command by its verb

            Use the verb.

            **Why:** it reads as an instruction.

            **Not checked:** judgement.

            ## Rationale

            ### Name a command by its verb

            Longer reasons.
            """
        assert _rules(_docs(**_directory(**{"docs/guidelines/cli.md": area}))) == []

    def test_a_comment_silences_a_section_that_is_not_a_rule(self) -> None:
        area = """\
            # CLI

            <!-- iglootools: ignore=rule-why it lists the commands, not a rule -->
            ## Commands

            A table.
            """
        assert _rules(_docs(**_directory(**{"docs/guidelines/cli.md": area}))) == []

    def test_a_comment_without_a_reason_is_reported(self) -> None:
        area = (
            "# CLI\n\n<!-- iglootools: ignore=rule-why -->\n## Commands\n\nA table.\n"
        )
        assert sorted(
            _rules(_docs(**_directory(**{"docs/guidelines/cli.md": area}))),
        ) == sorted(
            [DocRule.RULE_WHY, DocRule.INVALID_IGNORE],
        )


class TestRuleChecked:
    def test_a_rule_saying_neither_is_reported(self) -> None:
        guidelines = GUIDELINES.replace("**Not checked:** judgement.", "")
        assert _rules(_docs(**{"docs/guidelines.md": guidelines})) == [
            DocRule.RULE_CHECKED,
        ]

    def test_a_rule_naming_its_check_passes(self) -> None:
        guidelines = GUIDELINES.replace(
            "**Not checked:** judgement.",
            "**Checked by:** `test-sh`.",
        )
        assert _rules(_docs(**{"docs/guidelines.md": guidelines})) == []

    def test_a_reason_that_is_not_one_of_the_kinds_is_reported(self) -> None:
        guidelines = GUIDELINES.replace(
            "**Not checked:** judgement.",
            "**Not checked:** it takes judgement.",
        )
        assert _rules(_docs(**{"docs/guidelines.md": guidelines})) == [
            DocRule.RULE_CHECKED,
        ]

    def test_a_partly_checked_rule_says_both_on_one_line(self) -> None:
        guidelines = GUIDELINES.replace(
            "**Not checked:** judgement.",
            "**Checked by:** `test-sh`. **Not checked:** not written yet.",
        )
        assert _rules(_docs(**{"docs/guidelines.md": guidelines})) == []

    def test_an_exception_outside_the_entry_file_is_no_rule(self) -> None:
        area = """\
            # CLI

            ## Commands

            ### Exception: `sh` writes with `-o`

            Overrides the output rule.

            **Why:** its output is a script.

            **Retires when:** the next major release.
            """
        assert _rules(_docs(**_directory(**{"docs/guidelines/cli.md": area}))) == []

    def test_a_rule_with_an_exception_under_it_is_still_a_rule(self) -> None:
        area = """\
            # CLI

            ## Commands

            ### Give every command JSON output

            Offer `-o json`.

            **Why:** scripts read it.

            #### Exception: `sh` writes a script

            Its `-o` names a file.

            **Why:** its output is a script.

            **Retires when:** the next major release.
            """
        docs = _docs(**_directory(**{"docs/guidelines/cli.md": area}))
        assert [(f.rule, f.subject) for f in check_docs(docs)] == [
            (DocRule.RULE_CHECKED, "Give every command JSON output"),
        ]

    def test_a_section_without_its_why_is_left_to_rule_why(self) -> None:
        guidelines = GUIDELINES.replace("**Not checked:** judgement.", "")
        guidelines = guidelines.replace("**Why:** both are the same backup.", "")
        assert _rules(_docs(**{"docs/guidelines.md": guidelines})) == [
            DocRule.RULE_WHY,
        ]


class TestLinks:
    def test_a_link_to_a_missing_file_is_reported(self) -> None:
        readme = "# Demo\n\nSee [usage](docs/usage.md).\n"
        assert _rules(_docs(**{"README.md": readme})) == [DocRule.BROKEN_LINK]

    def test_a_link_to_a_missing_heading_is_reported(self) -> None:
        contributing = CONTRIBUTING.replace("guidelines.md#rules", "guidelines.md#gone")
        assert _rules(_docs(**{"CONTRIBUTING.md": contributing})) == [
            DocRule.BROKEN_LINK,
        ]

    def test_links_in_code_and_to_websites_are_not_checked(self) -> None:
        readme = (
            "# Demo\n\n`[x](missing.md)` and [site](https://example.com/missing).\n\n"
            "```markdown\n[x](missing.md)\n```\n"
        )
        assert _rules(_docs(**{"README.md": readme})) == []

    def test_a_link_to_this_repository_by_url_is_reported(self) -> None:
        setup = "# Setup\n\n[x](https://github.com/iglootools/demo/blob/main/x.md)\n"
        assert _rules(_docs(**{"docs/setup-development-environment.md": setup})) == [
            DocRule.SELF_LINK,
        ]

    def test_an_excluded_page_is_unchecked_but_still_a_target(
        self,
        tmp_path: Path,
    ) -> None:
        (tmp_path / "content").mkdir()
        (tmp_path / "content" / "page.md").write_text("[route](/hikes/banff)\n")
        (tmp_path / "README.md").write_text("[page](content/page.md)\n")
        docs = read_docs(
            tmp_path,
            ["README.md", "content/page.md"],
            is_common=False,
            repository=None,
            adr_on_default_branch=None,
            exclude=["content/**"],
        )
        assert list(docs.files) == ["README.md"]
        assert [f.rule for f in check_docs(docs) if f.rule is DocRule.BROKEN_LINK] == []


class TestPlainWords:
    def test_an_inflated_word_in_prose_is_reported(self) -> None:
        readme = "# Demo\n\nA robust tool. See [CONTRIBUTING.md](CONTRIBUTING.md).\n"
        findings = check_docs(_docs(**{"README.md": readme}))
        assert [(f.rule, f.subject, f.line) for f in findings] == [
            (DocRule.PLAIN_WORDS, "robust", 3),
        ]

    def test_a_phrase_is_reported_whatever_its_case(self) -> None:
        readme = (
            "# Demo\n\nIn order to start, see [CONTRIBUTING.md](CONTRIBUTING.md).\n"
        )
        assert _rules(_docs(**{"README.md": readme})) == [DocRule.PLAIN_WORDS]

    def test_code_comments_and_link_targets_are_not_prose(self) -> None:
        readme = dedent(
            """\
            # Demo

            Pass `--robust`. See [CONTRIBUTING.md](CONTRIBUTING.md#robust).
            <!-- a robust comment -->

            ```text
            leverage
            ```
            """,
        )
        rules = [
            finding.rule
            for finding in check_docs(_docs(**{"README.md": readme}))
            if finding.rule is DocRule.PLAIN_WORDS
        ]
        assert rules == []

    def test_a_word_containing_a_listed_one_passes(self) -> None:
        readme = "# Demo\n\nRobustness, crucially-named. [C](CONTRIBUTING.md)\n"
        assert _rules(_docs(**{"README.md": readme})) == []

    def test_a_reasoned_ignore_comment_silences_it(self) -> None:
        readme = (
            "# Demo\n\n<!-- iglootools: ignore=plain-words the statistics term -->\n"
            "A robust estimator. See [CONTRIBUTING.md](CONTRIBUTING.md).\n"
        )
        assert _rules(_docs(**{"README.md": readme})) == []
