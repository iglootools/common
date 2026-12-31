import os

from iglootools.foundation import process


def test_the_child_environment_drops_this_process_s_venv_and_mise_state() -> None:
    venv = "/w/common/.venv"
    environ = {
        "VIRTUAL_ENV": venv,
        "PATH": os.pathsep.join([f"{venv}/bin", "/w/nbkp/.venv/bin", "/usr/bin"]),
        "UV_RUN_RECURSION_DEPTH": "1",
        "__MISE_DIFF": "x",
        "__MISE_SESSION": "y",
        "MISE_TRUSTED_CONFIG_PATHS": "/w",
        "HOME": "/home/me",
    }
    assert process.child_environment(environ) == {
        "PATH": os.pathsep.join(["/w/nbkp/.venv/bin", "/usr/bin"]),
        "MISE_TRUSTED_CONFIG_PATHS": "/w",
        "HOME": "/home/me",
    }
