import subprocess
from collections.abc import Sequence
from pathlib import Path


class FakeGit:
    def __init__(
        self,
        current: str,
        *,
        has_branch: bool = True,
        delete_status: int = 0,
    ) -> None:
        self.current = current
        self.has_branch = has_branch
        self.delete_status = delete_status
        self.commands: list[list[str]] = []

    def __call__(
        self,
        command: Sequence[str],
        _directory: Path,
    ) -> subprocess.CompletedProcess[str]:
        self.commands.append(list(command))
        match list(command):
            case ["git", "branch", "--show-current"]:
                return subprocess.CompletedProcess(command, 0, f"{self.current}\n", "")
            case ["git", "worktree", "list", "--porcelain"]:
                return subprocess.CompletedProcess(
                    command,
                    0,
                    "worktree /repo\nHEAD abc\nbranch refs/heads/docs/x\n",
                    "",
                )
            case ["git", "show-ref", *_]:
                return subprocess.CompletedProcess(
                    command,
                    0 if self.has_branch else 1,
                    "",
                    "",
                )
            case ["git", "branch", "-q", "-d", _]:
                return subprocess.CompletedProcess(
                    command,
                    self.delete_status,
                    "",
                    "error: not fully merged",
                )
            case _:
                return subprocess.CompletedProcess(command, 0, "", "")
