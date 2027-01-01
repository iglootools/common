# AGENTS.md

This repository is the source of the shared iglootools guidelines, the Claude
Code plugin that delivers them, the reusable GitHub workflows every project
calls, and the `iglootools` command.

## Commands

- `uv run --no-sync iglootools repo checks preflight --quick`: every lint and
  the fast tests, before each commit.
- `uv run --no-sync iglootools repo checks preflight`: every lint and test CI
  runs, before review and after a change it might break.
- `mise deps install` in a new clone or worktree, before any of them.
- `uv run --no-sync iglootools repo checks list` names every check.
- `uv run --no-sync iglootools repo checks gen` after adding, renaming or
  removing a heading in a Markdown file, editing `hooks/hooks.json`, a skill, an
  agent or a runbook under `audit/`, changing a mise task, an `iglootools`
  command or a `[tool.iglootools]` setting
  (`src/iglootools/projectfacts/declared.py`), the sections a check enforces
  (`CHECK_RULES`, a `ruletable.py`), or changing the checks' settings in
  pyproject.toml: it regenerates the mise tasks, the tables of contents, the
  hooks, the copies of the skills and agents under `.claude/`, the task
  reference, the command, settings and rule tables, and the rules' Checked by
  paragraphs. `uv run --no-sync iglootools repo checks fmt` after editing any
  file.

## Guidelines

`.claude/settings.json` runs the plugin's hooks from this checkout, so a session
started here gets the guideline indexes from the working tree
([internals.md](docs/internals.md#how-common-applies-its-own-guidelines)). If
the session started without them (no `# iglootools common guidelines` in
context), tell the user, and read [guidelines/README.md](guidelines/README.md)
and the `README.md` of each directory under [guidelines/](guidelines/)
yourself. Before
any change, including a change to the guidelines themselves, read in full every
file their rows send you to: here that is
[coding/general.md](guidelines/coding/general.md) and
[coding/python.md](guidelines/coding/python.md) for any code change,
[coding/testing.md](guidelines/coding/testing.md) for a change to a test, and
[coding/git.md](guidelines/coding/git.md) before committing.

## Where things are

[CONTRIBUTING.md](CONTRIBUTING.md) indexes every document, including which to
read before changing the plugin's skills, hooks or agents.
