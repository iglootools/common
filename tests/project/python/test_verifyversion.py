"""
The guard against 0.0.0 wheels.

It is the only check between a fallback-versioned wheel and PyPI, where a version number
can never be reused. Ported from nbkp's tests.
"""

import zipfile
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from iglootools.cli import app

PYPROJECT = """\
[project]
name = "nbkp"

[tool.uv-dynamic-versioning]
fallback-version = "0.0.0"
"""


def project(root: Path, pyproject: str = PYPROJECT) -> Path:
    (root / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    (root / "dist").mkdir()
    return root


def wheel(root: Path, version: str, *, filename_version: str | None = None) -> Path:
    path = root / "dist" / f"nbkp-{filename_version or version}-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            f"nbkp-{version}.dist-info/METADATA",
            f"Metadata-Version: 2.4\nName: nbkp\nVersion: {version}\n",
        )
    return path


def verify(root: Path) -> tuple[int, str]:
    result = CliRunner().invoke(
        app,
        ["--root", str(root), "repo", "python", "verify-version"],
    )
    return result.exit_code, result.output


def test_fallback_version_fails(tmp_path: Path) -> None:
    wheel(project(tmp_path), "0.0.0")
    code, output = verify(tmp_path)
    assert code == 1
    assert "dist/nbkp-0.0.0-py3-none-any.whl" in output


def test_fallback_among_good_wheels_fails(tmp_path: Path) -> None:
    wheel(project(tmp_path), "1.2.3")
    wheel(tmp_path, "0.0.0")
    assert verify(tmp_path)[0] == 1


def test_empty_dist_dir_fails(tmp_path: Path) -> None:
    """A build that produced no wheel must not pass as verified."""
    assert verify(project(tmp_path))[0] == 1


@pytest.mark.parametrize("version", ["1.0.0.dev0", "10.0.0", "0.2.1.post5.dev0"])
def test_real_version_passes(tmp_path: Path, version: str) -> None:
    wheel(project(tmp_path), version)
    assert verify(tmp_path) == (0, f"nbkp-{version}-py3-none-any.whl: {version}\n")


def test_version_read_from_metadata_not_filename(tmp_path: Path) -> None:
    wheel(project(tmp_path), "0.0.0", filename_version="1.0.0")
    assert verify(tmp_path)[0] == 1


def test_wheel_without_metadata_is_an_error(tmp_path: Path) -> None:
    with zipfile.ZipFile(
        project(tmp_path) / "dist" / "nbkp-1.0.0-py3-none-any.whl",
        "w",
    ) as zf:
        zf.writestr("nbkp/__init__.py", "")
    code, output = verify(tmp_path)
    assert code == 1
    assert "no .dist-info/METADATA" in output


def test_a_project_without_a_fallback_version_is_an_error(tmp_path: Path) -> None:
    wheel(project(tmp_path, '[project]\nname = "nbkp"\n'), "1.0.0")
    code, output = verify(tmp_path)
    assert code == 1
    assert "fallback-version" in output


class TestBuild:
    """`repo python build` holds what it built to the same guard."""

    @staticmethod
    def _build(root: Path, version: str, *, fallback: str = "") -> Result:
        """Build a package whose own backend, which needs no network, writes a wheel."""
        (root / "pyproject.toml").write_text(
            '[project]\nname = "nbkp"\nversion = "1"\n'
            '[build-system]\nrequires = []\nbuild-backend = "backend"\n'
            f'backend-path = ["."]\n{fallback}',
            encoding="utf-8",
        )
        (root / "backend.py").write_text(
            "import pathlib, zipfile\n"
            "def build_wheel(directory, config_settings=None, metadata=None):\n"
            f"    name = 'nbkp-{version}-py3-none-any.whl'\n"
            "    with zipfile.ZipFile(f'{directory}/{name}', 'w') as archive:\n"
            f"        path = 'nbkp-{version}.dist-info/METADATA'\n"
            f"        archive.writestr(path, 'Name: x\\nVersion: {version}\\n')\n"
            "    return name\n"
            "def build_sdist(directory, config_settings=None):\n"
            f"    name = 'nbkp-{version}.tar.gz'\n"
            "    (pathlib.Path(directory) / name).touch()\n"
            "    return name\n",
            encoding="utf-8",
        )
        return CliRunner().invoke(app, ["--root", str(root), "repo", "python", "build"])

    GUARD = '[tool.uv-dynamic-versioning]\nfallback-version = "0.0.0"\n'

    @pytest.mark.parametrize(
        ("version", "guard", "code"),
        [("0.0.0", GUARD, 1), ("1.2.3", GUARD, 0), ("0.0.0", "", 0)],
        ids=["fallback", "released", "no-guard"],
    )
    def test_a_wheel_with_the_fallback_version_fails_the_build(
        self,
        tmp_path: Path,
        version: str,
        guard: str,
        code: int,
    ) -> None:
        result = self._build(tmp_path, version, fallback=guard)
        assert f"Built dist/nbkp-{version}-py3-none-any.whl" in result.output
        assert result.exit_code == code
