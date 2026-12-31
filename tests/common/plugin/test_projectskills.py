from pathlib import Path

import pytest

from iglootools.common.plugin import projectskills
from iglootools.common.plugin.projectskills import Changes, SkillsError, SkillsErrorKind

NAMES = frozenset({"audit-pr", "audit-pr-stack", "auditor"})
SKILL = Path("skills/audit-pr/SKILL.md")


def _write(root: Path, path: str, text: str) -> None:
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(text, encoding="utf-8")


def _plugin(root: Path) -> None:
    _write(
        root,
        "skills/audit-pr/SKILL.md",
        "---\ndescription: Audit.\n---\n\n"
        "Follow `${CLAUDE_PLUGIN_ROOT}/audit/branch-range.md`.\n",
    )
    _write(root, "agents/auditor.md", "---\nname: auditor\n---\n\nAudit.\n")
    _write(
        root,
        "audit/branch-range.md",
        '# Range\n\nUse `subagent_type: "iglootools:auditor"`.\n',
    )


class TestProjectText:
    def test_plugin_paths_become_paths_from_the_root(self) -> None:
        text = projectskills.project_text(
            SKILL,
            "Read `${CLAUDE_PLUGIN_ROOT}/guidelines/coding/git.md`.\n",
            NAMES,
        )
        assert "Read `guidelines/coding/git.md`.\n" in text

    def test_runbooks_are_read_from_their_copies(self) -> None:
        text = projectskills.project_text(
            SKILL,
            "Follow `${CLAUDE_PLUGIN_ROOT}/audit/branch-range.md`.\n",
            NAMES,
        )
        assert "Follow `.claude/audit/branch-range.md`.\n" in text

    def test_the_plugin_s_names_lose_their_namespace(self) -> None:
        text = projectskills.project_text(
            SKILL,
            "Run `/iglootools:audit-pr-stack`, then `/iglootools:audit-pr`, with"
            ' `subagent_type: "iglootools:auditor"`.\n',
            NAMES,
        )
        assert (
            'Run `/audit-pr-stack`, then `/audit-pr`, with `subagent_type: "auditor"`.'
        ) in text

    @pytest.mark.parametrize(
        "text",
        ["See $CLAUDE_PLUGIN_ROOT.\n", "Run `/iglootools:other-skill`.\n"],
        ids=["plugin-root", "unknown-name"],
    )
    def test_what_only_the_plugin_resolves_is_refused(self, text: str) -> None:
        with pytest.raises(SkillsError) as raised:
            projectskills.project_text(SKILL, text, NAMES)
        assert raised.value.kind == SkillsErrorKind.LEFTOVER

    def test_the_header_follows_the_front_matter(self) -> None:
        text = projectskills.project_text(
            SKILL,
            "---\ndescription: Audit.\n---\n\nBody.\n",
            NAMES,
        )
        assert text.startswith("---\ndescription: Audit.\n---\n\n<!-- Generated ")
        assert projectskills.source_of(text) == SKILL

    def test_a_file_without_front_matter_starts_with_the_header(self) -> None:
        text = projectskills.project_text(Path("audit/x.md"), "# X\n", NAMES)
        assert text.startswith("<!-- Generated ")
        assert text.endswith("\n\n# X\n")


def test_names_are_the_plugin_s_skills_and_agents() -> None:
    sources = [SKILL, Path("agents/auditor.md"), Path("audit/branch-range.md")]
    assert projectskills.names(sources) == frozenset({"audit-pr", "auditor"})


class TestGenerate:
    def test_it_writes_then_finds_nothing_to_do(self, tmp_path: Path) -> None:
        _plugin(tmp_path)
        copies = projectskills.plan(tmp_path, projectskills.plugin_sources(tmp_path))
        pending = projectskills.changes(tmp_path, copies)
        assert set(pending.written) == {
            Path(".claude/skills/audit-pr/SKILL.md"),
            Path(".claude/agents/auditor.md"),
            Path(".claude/audit/branch-range.md"),
        }
        projectskills.apply(tmp_path, copies, pending)
        assert projectskills.changes(tmp_path, copies) == Changes((), ())
        runbook = tmp_path / ".claude/audit/branch-range.md"
        assert 'subagent_type: "auditor"' in runbook.read_text(encoding="utf-8")

    def test_a_copy_whose_source_is_gone_is_removed(self, tmp_path: Path) -> None:
        _plugin(tmp_path)
        copies = projectskills.plan(tmp_path, projectskills.plugin_sources(tmp_path))
        projectskills.apply(
            tmp_path,
            copies,
            projectskills.changes(tmp_path, copies),
        )
        (tmp_path / SKILL).unlink()
        copies = projectskills.plan(tmp_path, projectskills.plugin_sources(tmp_path))
        pending = projectskills.changes(tmp_path, copies)
        assert pending.removed == (Path(".claude/skills/audit-pr/SKILL.md"),)
        projectskills.apply(tmp_path, copies, pending)
        assert not (tmp_path / ".claude/skills").exists()

    def test_a_file_written_by_hand_is_never_replaced(self, tmp_path: Path) -> None:
        _plugin(tmp_path)
        _write(tmp_path, ".claude/agents/auditor.md", "---\nname: auditor\n---\n")
        with pytest.raises(SkillsError) as raised:
            projectskills.plan(tmp_path, projectskills.plugin_sources(tmp_path))
        assert raised.value.kind == SkillsErrorKind.TAKEN

    def test_files_written_by_hand_are_left_alone(self, tmp_path: Path) -> None:
        _plugin(tmp_path)
        _write(tmp_path, ".claude/skills/own/SKILL.md", "---\nname: own\n---\n")
        copies = projectskills.plan(tmp_path, projectskills.plugin_sources(tmp_path))
        projectskills.apply(
            tmp_path,
            copies,
            projectskills.changes(tmp_path, copies),
        )
        assert (tmp_path / ".claude/skills/own/SKILL.md").is_file()
