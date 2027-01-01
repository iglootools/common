import pytest

from iglootools.projectfacts.locks import (
    Lock,
    NoBuildConstraintsError,
    build_requirements,
    changed_files,
    lock_command,
    lock_environment,
)


def test_each_lock_has_its_tools_command() -> None:
    assert lock_command(Lock.MISE, "mise") == ["mise", "lock"]
    assert lock_command(Lock.UV, "/bin/uv", ["--upgrade-package", "typer"]) == [
        "/bin/uv",
        "lock",
        "--upgrade-package",
        "typer",
    ]
    assert lock_command(Lock.PNPM, "/bin/pnpm") == [
        "/bin/pnpm",
        "install",
        "--lockfile-only",
    ]


def test_mise_locks_without_an_interpreter_chosen_by_the_environment() -> None:
    env = lock_environment(Lock.MISE, {"MISE_PYTHON_VERSION": "3.12", "HOME": "/h"})
    assert env == {"HOME": "/h"}


def test_uv_locks_on_mises_python_with_downloads_off() -> None:
    env = lock_environment(Lock.UV, {}, "/mise/python")
    assert env == {"UV_PYTHON": "/mise/python", "UV_PYTHON_DOWNLOADS": "never"}


def test_uv_keeps_the_interpreter_a_mise_task_already_set() -> None:
    env = lock_environment(Lock.UV, {"UV_PYTHON": "/task/python"}, "/mise/python")
    assert env["UV_PYTHON"] == "/task/python"


def test_changed_files_lists_modified_and_untracked_paths() -> None:
    porcelain = " M mise.lock\n?? .mise/locks/npm-renovate-44/\n"
    assert changed_files(porcelain) == ["mise.lock", ".mise/locks/npm-renovate-44/"]


def test_the_build_lock_compiles_the_constraints_with_their_hashes() -> None:
    command = lock_command(Lock.BUILD, "/bin/uv")
    assert command[:4] == ["/bin/uv", "pip", "compile", "-"]
    assert "--generate-hashes" in command
    assert "--universal" in command
    assert command[-2:] == ["--output-file", "build-constraints.txt"]


def test_the_build_lock_is_compiled_on_mises_python_with_downloads_off() -> None:
    env = lock_environment(Lock.BUILD, {}, "/mise/python")
    assert env == {"UV_PYTHON": "/mise/python", "UV_PYTHON_DOWNLOADS": "never"}


def test_build_requirements_are_the_constraints_one_per_line() -> None:
    pyproject = """\
[tool.uv]
build-constraint-dependencies = ["hatchling==1.33.0", "pluggy==1.7.0"]
"""
    assert build_requirements(pyproject) == "hatchling==1.33.0\npluggy==1.7.0\n"


def test_build_requirements_refuse_a_project_that_pins_none() -> None:
    with pytest.raises(NoBuildConstraintsError):
        build_requirements('[project]\nname = "demo"\n')
