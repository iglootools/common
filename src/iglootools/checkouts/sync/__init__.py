"""
Bring one checkout in line with GitHub: its default branch current, merged ones gone.

A clean checkout is switched to its default branch from whatever it is on, and the
branch it leaves is kept unless it merged. A checkout with uncommitted changes is never
switched, unless forced, which stashes the changes first. A branch with commits its
default branch lacks is never deleted. Each of these is someone's work, and is reported.
Which branches go follows prune-branches: those whose latest pull request merged, on
GitHub and locally, and the worktrees and branches Claude Code's agents left with
nothing unmerged. Last, the project's pins on iglootools/common are compared with its
newest release, which sync reports and leaves to `pins adopt`.
"""
