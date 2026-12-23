import tomllib
from pathlib import Path
from textwrap import dedent

from iglootools.adoption import typechecker
from iglootools.adoption.callers import AdditionKind

PYRIGHT_PROJECT = dedent(
    """\
    [project]
    name = "demo"

    [build-system]
    requires = ["hatchling"]

    [dependency-groups]
    dev = [
      "ruff>=0.17,<0.18",
      "pyright>=1.1,<2.0",
    ]

    [tool.pyright]
    include = ["demo", "tests"]
    extraPaths = ["build-scripts"]
    pythonVersion = "3.14"
    typeCheckingMode = "strict"
    reportUnnecessaryTypeIgnoreComment = "error"
    # the venv, for editors
    venvPath = "."
    venv = ".venv"

    # Module boundaries.
    [tool.importlinter]
    root_package = "demo"
    """,
)

EXTENSIONS = dedent(
    """\
    {
      "recommendations": [
        "ms-python.python",
        "ms-python.vscode-pylance",
        "charliermarsh.ruff"
      ]
    }
    """,
)

SETTINGS = dedent(
    """\
    {
      // The in-project venv.
      "python.defaultInterpreterPath": "${workspaceFolder}/.venv/bin/python",
      "editor.formatOnSave": true
    }
    """,
)


def _write(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


class TestPyproject:
    def test_pyright_s_table_becomes_ty_s(self) -> None:
        migrated = typechecker.with_ty(PYRIGHT_PROJECT)
        assert migrated is not None
        tool = tomllib.loads(migrated)["tool"]
        assert "pyright" not in tool
        assert tool["ty"] == {
            "environment": {"python": ".venv", "extra-paths": ["build-scripts"]},
            "src": {"include": ["demo", "tests"]},
            "rules": {"all": "error"},
            "analysis": {"respect-type-ignore-comments": False},
            "terminal": {"error-on-warning": True},
        }

    def test_the_next_table_keeps_its_comment(self) -> None:
        migrated = typechecker.with_ty(PYRIGHT_PROJECT)
        assert migrated is not None
        assert "\n\n# Module boundaries.\n[tool.importlinter]\n" in migrated

    def test_the_dev_dependency_moves_to_ty(self) -> None:
        migrated = typechecker.with_ty(PYRIGHT_PROJECT)
        assert migrated is not None
        dev = tomllib.loads(migrated)["dependency-groups"]["dev"]
        assert dev == ["ruff>=0.17,<0.18", typechecker.TY_REQUIREMENT]

    def test_a_project_on_ty_already_is_left_alone(self) -> None:
        migrated = typechecker.with_ty(PYRIGHT_PROJECT)
        assert migrated is not None
        assert typechecker.with_ty(migrated) is None

    def test_a_setting_without_a_counterpart_keeps_pyright_s_table(self) -> None:
        pyproject = PYRIGHT_PROJECT.replace(
            'venv = ".venv"\n',
            'venv = ".venv"\nreportMissingImports = false\n',
        )
        migrated = typechecker.with_ty(pyproject)
        assert migrated is not None
        tool = tomllib.loads(migrated)["tool"]
        assert "pyright" in tool
        assert "ty" not in tool


class TestVSCode:
    def test_pylance_gives_way_to_ty_s_extension(self) -> None:
        migrated = typechecker.with_ty_extension(EXTENSIONS)
        assert migrated is not None
        assert '"astral-sh.ty"' in migrated
        assert "pylance" not in migrated

    def test_the_language_server_goes_under_the_interpreter(self) -> None:
        migrated = typechecker.without_language_server(SETTINGS)
        assert migrated is not None
        lines = migrated.splitlines()
        interpreter = next(
            i for i, line in enumerate(lines) if "defaultInterpreterPath" in line
        )
        assert lines[interpreter + 2] == '  "python.languageServer": "None",'

    def test_a_language_server_already_chosen_is_left_alone(self) -> None:
        settings = SETTINGS.replace(
            '"editor.formatOnSave"',
            '"python.languageServer": "Pylance",\n  "editor.formatOnSave"',
        )
        assert typechecker.without_language_server(settings) is None


class TestMigrate:
    def test_a_python_project_moves_its_config_and_editor(
        self,
        tmp_path: Path,
    ) -> None:
        root = _write(
            tmp_path,
            {
                "pyproject.toml": PYRIGHT_PROJECT,
                ".vscode/extensions.json": EXTENSIONS,
                ".vscode/settings.json": SETTINGS,
            },
        )
        migrated = typechecker.migrate(root, {})
        assert sorted(str(path.relative_to(root)) for path in migrated) == [
            ".vscode/extensions.json",
            ".vscode/settings.json",
            "pyproject.toml",
        ]
        assert {addition.kind for addition in migrated.values()} == {
            AdditionKind.TYPE_CHECKER,
        }

    def test_a_project_that_builds_nothing_keeps_its_editor(
        self,
        tmp_path: Path,
    ) -> None:
        pyproject = '[project]\nname = "site"\n'
        root = _write(
            tmp_path,
            {"pyproject.toml": pyproject, ".vscode/extensions.json": EXTENSIONS},
        )
        assert typechecker.migrate(root, {}) == {}

    def test_the_rewrites_adopting_made_are_built_on(self, tmp_path: Path) -> None:
        root = _write(tmp_path, {"pyproject.toml": "[project]\n"})
        texts = {root / "pyproject.toml": PYRIGHT_PROJECT}
        [addition] = typechecker.migrate(root, texts).values()
        assert "[tool.ty.rules]" in addition.text
