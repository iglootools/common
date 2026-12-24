import tomllib
from textwrap import dedent

from iglootools.projectsetup import typechecker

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
