from pathlib import Path
from textwrap import dedent

from iglootools.projectfacts.shipped import Shipped, read_shipped

PACKAGE = """\
    [project]
    name = "demo-tool"
    scripts = { demo = "demo_tool.cli:app" }

    [build-system]
    requires = ["hatchling"]

    [tool.uv.workspace]
    members = ["tools/*"]
    """

MEMBER = """\
    [project]
    name = "iglootools-demo"
    scripts = { iglootools-demo = "iglootools_demo.cli:app" }
    """


def _project(root: Path, files: dict[str, str]) -> Shipped:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dedent(text), encoding="utf-8")
    return read_shipped(root, frozenset(files))


def test_a_package_ships_its_own_command_and_not_its_members(tmp_path: Path) -> None:
    shipped = _project(
        tmp_path,
        {
            "pyproject.toml": PACKAGE,
            "src/demo_tool/__init__.py": "",
            "src/demo_tool/__main__.py": "",
            "src/demo_tool/cli.py": "",
            "src/demo_tool/disks/__init__.py": "",
            "src/demo_tool/disks/mount.py": "",
            "tools/iglootools-demo/pyproject.toml": MEMBER,
            "tools/iglootools-demo/iglootools_demo/cli.py": "",
        },
    )
    assert shipped == Shipped(
        commands=("demo",),
        modules=("src/demo_tool/cli.py", "src/demo_tool/disks"),
    )


def test_a_project_that_is_no_package_ships_its_members(tmp_path: Path) -> None:
    shipped = _project(
        tmp_path,
        {
            "pyproject.toml": """\
                [project]
                name = "infra"

                [tool.uv.workspace]
                members = ["tools/*"]
                """,
            "tools/iglootools-demo/pyproject.toml": MEMBER,
            "tools/iglootools-demo/iglootools_demo/__init__.py": "",
            "tools/iglootools-demo/iglootools_demo/cli.py": "",
            "tools/iglootools-demo/tests/test_cli.py": "",
        },
    )
    assert shipped == Shipped(
        commands=("iglootools-demo",),
        modules=("tools/iglootools-demo/iglootools_demo/cli.py",),
    )


def test_a_project_without_python_of_its_own_ships_nothing(tmp_path: Path) -> None:
    files = {"pyproject.toml": '[project]\nname = "site"\n', "scripts/build.py": ""}
    assert _project(tmp_path, files) == Shipped()
    assert read_shipped(tmp_path, frozenset()) == Shipped()
