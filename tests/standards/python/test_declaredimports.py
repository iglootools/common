from pathlib import Path
from textwrap import dedent

import pytest

from iglootools.standards.python.codelint import CodeFinding, CodeRule, check_files
from iglootools.standards.python.declaredimports import published_package

_DISTRIBUTIONS = {
    "yaml": ["PyYAML"],
    "github": ["PyGithub"],
    "pytest": ["pytest"],
    "iglootools_demo": ["iglootools-demo"],
}
_PUBLISHED = published_package(
    "demo",
    ["pyyaml>=6.0", "pygithub"],
    in_src=False,
    distributions=_DISTRIBUTIONS,
)


def _check(source: str, path: str = "demo/core.py") -> list[CodeFinding]:
    return check_files({Path(path): dedent(source)}, _PUBLISHED)


@pytest.mark.parametrize(
    "source",
    [
        "import os.path",
        "from demo.config import load",
        "from . import config",
        "import yaml",
        "from github.Auth import Token",
        "import typing\nif typing.TYPE_CHECKING:\n    from _typeshed import X\n",
    ],
)
def test_what_an_installation_brings_can_be_imported(source: str) -> None:
    assert _check(source) == []


@pytest.mark.parametrize("module", ["pytest", "iglootools_demo", "tests", "unknown"])
def test_what_only_a_checkout_has_is_reported(module: str) -> None:
    source = f"import yaml\n\ndef run() -> None:\n    from {module}.sub import x\n"
    assert _check(source) == [
        CodeFinding(Path("demo/core.py"), 4, CodeRule.UNDECLARED_IMPORT, module),
    ]


def test_what_runs_instead_of_a_type_checking_block_is_reported() -> None:
    source = "if TYPE_CHECKING:\n    import a\nelse:\n    import pytest\n"
    assert [finding.subject for finding in _check(source)] == ["pytest"]


def test_a_finding_can_be_silenced_with_a_reason() -> None:
    comment = "# iglootools: ignore=undeclared-import found at run time"
    assert _check(f"import pytest  {comment}\n") == []


def test_code_that_is_not_published_imports_what_it_likes() -> None:
    assert _check("import pytest\n", "tests/test_core.py") == []
    assert _check("import pytest\n", "tools/demo/cli.py") == []


def test_a_package_under_src_is_found() -> None:
    published = published_package("demo", [], in_src=True, distributions={})
    files = {Path("src/demo/core.py"): "import yaml\n"}
    assert [finding.subject for finding in check_files(files, published)] == ["yaml"]
