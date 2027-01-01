import json
from dataclasses import replace
from pathlib import Path

import pytest
from typer.testing import CliRunner

from iglootools.cli import app
from iglootools.foundation import rules
from iglootools.projectfacts.settings import Settings
from iglootools.standards.checks import coverage
from iglootools.standards.checks.coverage import compute_coverage
from iglootools.standards.checks.model import (
    Check,
    Context,
    Family,
    Files,
    Finder,
    Kind,
)
from iglootools.standards.checks.output import (
    NO_FIXED_SET,
    coverage_json,
    format_coverage,
)
from iglootools.standards.checks.registry import assemble, declare, lint
from tests.conftest import track


def _check(name: str, files: Files | None, family: Family = Family.LINT) -> Check:
    return Check(family, name, f"Check {name}", Kind.COMMAND, (name,), files=files)


def _context(
    root: Path,
    *tracked: str,
    pyproject: dict[str, object] | None = None,
) -> Context:
    return Context(root, frozenset(tracked), pyproject or {}, frozenset(), Settings())


def _no_scripts(_root: Path) -> list[Path]:
    return []


class TestComputeCoverage:
    def test_a_glob_matches_the_whole_path_at_any_depth(self, tmp_path: Path) -> None:
        context = _context(tmp_path, "README.md", "docs/a.md", "a.py")
        found = compute_coverage(
            [_check("md", Files(("**/*.md",)))],
            context,
            find_scripts=_no_scripts,
        )
        assert found.checks[0].paths == ("README.md", "docs/a.md")
        assert found.uncovered == ("a.py",)

    def test_an_exclude_drops_a_directory_or_a_glob(self, tmp_path: Path) -> None:
        context = _context(tmp_path, "README.md", "content/a.md", "docs/b.md")
        found = compute_coverage(
            [_check("md", Files(("**/*.md",), ("content/", "docs/*.md")))],
            context,
            find_scripts=_no_scripts,
        )
        assert found.checks[0].paths == ("README.md",)

    def test_a_check_with_no_fixed_set_covers_nothing(self, tmp_path: Path) -> None:
        context = _context(tmp_path, "a.py")
        found = compute_coverage(
            [_check("pytest", None, Family.TEST)],
            context,
            find_scripts=_no_scripts,
        )
        assert found.checks[0].paths is None
        assert found.uncovered == ("a.py",)

    def test_dprint_covers_what_its_plugins_format_less_its_excludes(
        self,
        tmp_path: Path,
    ) -> None:
        (tmp_path / "dprint.json").write_text(
            '{\n  // a comment\n  "excludes": [".mise/locks/"],\n  "plugins": [\n'
            '    "npm:@dprint/toml@0.10.0", "npm:dprint-plugin-yaml@0.6.0"\n  ]\n}',
            encoding="utf-8",
        )
        context = _context(
            tmp_path,
            "mise.toml",
            "a.yml",
            "b.json",
            ".mise/locks/x/lock.yaml",
        )
        found = compute_coverage(
            [_check("dprint", declare.DPRINT_FILES)],
            context,
            find_scripts=_no_scripts,
        )
        assert found.checks[0].paths == ("a.yml", "mise.toml")
        assert found.checks[0].exclude == (".mise/locks/",)

    def test_a_malformed_dprint_json_is_an_error(self, tmp_path: Path) -> None:
        (tmp_path / "dprint.json").write_text("{", encoding="utf-8")
        with pytest.raises(coverage.ToolConfigError) as raised:
            compute_coverage(
                [_check("dprint", declare.DPRINT_FILES)],
                _context(tmp_path),
                find_scripts=_no_scripts,
            )
        assert raised.value.path == "dprint.json"

    def test_rumdl_leaves_out_what_its_config_excludes(self, tmp_path: Path) -> None:
        (tmp_path / ".rumdl.toml").write_text(
            'exclude = ["docs/cli-reference.md"]\n',
            encoding="utf-8",
        )
        context = _context(tmp_path, "README.md", "docs/cli-reference.md")
        found = compute_coverage(
            [_check("markdown", declare.RUMDL_FILES)],
            context,
            find_scripts=_no_scripts,
        )
        assert found.checks[0].paths == ("README.md",)

    def test_shell_covers_the_scripts_shell_lint_finds(self, tmp_path: Path) -> None:
        def find_scripts(_root: Path) -> list[Path]:
            return [Path("mise-tasks/lint-links")]

        context = _context(tmp_path, "mise-tasks/lint-links", "vendored.sh")
        found = compute_coverage(
            [_check("shell", lint.SHELL_FILES)],
            context,
            find_scripts=find_scripts,
        )
        assert found.checks[0].paths == ("mise-tasks/lint-links",)
        assert found.uncovered == ("vendored.sh",)


def test_files_group_by_suffix_or_name_most_numerous_first() -> None:
    grouped = coverage.group_by_type(["LICENSE", "a.txt", "b.txt", ".gitattributes"])
    assert list(grouped) == [".txt", ".gitattributes", "LICENSE"]


class TestRegistry:
    def test_tests_and_commits_have_no_fixed_set(self, tmp_path: Path) -> None:
        context = _context(
            tmp_path,
            "tests/test_a.py",
            pyproject={"project": {"name": "a"}, "build-system": {}},
        )
        files = {(c.family, c.name): c.files for c in assemble.available(context)}
        assert files[Family.TEST, "pytest"] is None
        assert files[Family.LINT, "commits"] is None
        assert files[Family.LINT, "ruff"] == declare.PYTHON_FILES
        assert files[Family.LINT, "shell"] == Files(
            ("**/*.sh", "**/*.bash"),
            finder=Finder.SHELL,
        )

    def test_ty_reads_what_its_include_names(self, tmp_path: Path) -> None:
        context = _context(
            tmp_path,
            pyproject={
                "build-system": {},
                "tool": {"ty": {"src": {"include": ["src", "tests/"]}}},
            },
        )
        (types,) = [c for c in assemble.available(context) if c.name == "types"]
        assert types.files == Files(
            ("src/**/*.py", "src/**/*.pyi", "tests/**/*.py", "tests/**/*.pyi"),
        )


class TestOutput:
    def _coverage(self, tmp_path: Path) -> coverage.Coverage:
        context = _context(tmp_path, "README.md", "LICENSE")
        return compute_coverage(
            [
                replace(_check("md", Files(("**/*.md",))), rules=(rules.DOCS_LINT,)),
                _check("pytest", None, Family.TEST),
            ],
            context,
            find_scripts=_no_scripts,
        )

    def test_each_check_shows_its_count_and_globs(self, tmp_path: Path) -> None:
        lines = format_coverage(self._coverage(tmp_path), files=False)
        assert lines == [
            "lint",
            "  md (lint-md): Check md",
            (
                "    rule: guidelines/documentation/layout.md › Check the documents"
                " with `repo docs lint`"
            ),
            "    1 file: **/*.md",
            "test",
            "  pytest (test-pytest, quick): Check pytest",
            f"    {NO_FIXED_SET}",
            "Read by no check: 1 file",
            "  LICENSE: 1",
        ]

    def test_files_names_each_file(self, tmp_path: Path) -> None:
        lines = format_coverage(self._coverage(tmp_path), files=True)
        assert "      README.md" in lines
        assert "    LICENSE" in lines

    def test_json_gives_no_count_where_there_is_no_fixed_set(
        self,
        tmp_path: Path,
    ) -> None:
        data = coverage_json(self._coverage(tmp_path))
        assert [c["file_count"] for c in data["checks"]] == [1, None]
        assert [c["rules"] for c in data["checks"]] == [
            [
                {
                    "document": "guidelines/documentation/layout.md",
                    "heading": "Check the documents with `repo docs lint`",
                },
            ],
            [],
        ]
        assert data["uncovered"] == {
            "file_count": 1,
            "by_type": {"LICENSE": ["LICENSE"]},
        }


def test_the_command_lists_the_checks_as_json(git_repo: Path) -> None:
    track(git_repo, "README.md", "# Demo\n")
    track(git_repo, "notes.txt", "notes\n")
    result = CliRunner().invoke(
        app,
        ["--root", str(git_repo), "repo", "checks", "list", "-o", "json"],
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    markdown = next(c for c in data["checks"] if c["name"] == "markdown")
    assert markdown["files"] == ["README.md"]
    assert data["uncovered"]["by_type"] == {".txt": ["notes.txt"]}
