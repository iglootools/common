from pathlib import Path

from iglootools.foundation.kebab import kebab
from iglootools.standards.docs.doclint.model import DocFinding, DocRule
from iglootools.standards.docs.output import format_doc_finding
from iglootools.standards.githubsettings.model import SettingKind
from iglootools.standards.python.cli import format_code_finding
from iglootools.standards.python.codelint import CodeFinding, CodeRule
from iglootools.standards.setup.cli.setupcheck import format_finding
from iglootools.standards.setup.findings import SetupFinding, SetupRule


def test_words_are_joined_with_hyphens() -> None:
    assert kebab(SettingKind.RELEASE_TAG_RULESET) == "release-tag-ruleset"


def test_a_finding_names_its_rule_as_an_ignore_comment_does() -> None:
    path = Path("a")
    assert [
        line.rpartition(" ")[2]
        for line in (
            format_code_finding(CodeFinding(path, 1, CodeRule.EXIT_CODE, "3")),
            format_doc_finding(DocFinding(path, 1, DocRule.RULE_WHY, "x")),
            format_finding(SetupFinding(path, 1, SetupRule.BARE_TOOL, "x")),
        )
    ] == ["[exit-code]", "[rule-why]", "[bare-tool]"]
