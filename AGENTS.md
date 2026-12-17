# AGENTS.md

This repository is the source of the shared iglootools guidelines, the Claude
Code plugin that delivers them, the reusable GitHub workflows every project
calls, and the `iglootools` command.

## Commands

- `mise run preflight-quick`: every lint and the fast tests, before each
  commit.
- `mise run preflight`: every lint and test CI runs, before review and
  after a change it might break.
- `mise tasks` lists the rest.
- `mise run gen` after adding, renaming or removing a heading in a Markdown
  file, changing a mise task or an `iglootools`
  command, or changing the checks' settings in pyproject.toml: it regenerates
  the mise tasks, the tables of contents, the task reference and the
  command table. `mise run fmt` after editing any file.

## Guidelines

A session started here loads the plugin from this checkout: `mise.toml` sets
`CLAUDE_CODE_PLUGIN_DIRS` to it, so its hook puts the guideline indexes in
context, from the working tree, and its skills and agents are the branch's
([internals.md](docs/internals.md#load-the-plugin-from-the-working-tree-in-commons-own-sessions)).
If the session started without them (no `# iglootools common guidelines` in
context, as when Claude Code was not started from a shell mise activates), tell
the user, and read [guidelines/README.md](guidelines/README.md) and the
`README.md` of each directory under [guidelines/](guidelines/) yourself. Before
any change, including a change to the guidelines themselves, read in full every
file their rows send you to: here that is
[coding/general.md](guidelines/coding/general.md) and
[coding/python.md](guidelines/coding/python.md) for any code change,
[coding/testing.md](guidelines/coding/testing.md) for a change to a test, and
[coding/git.md](guidelines/coding/git.md) before committing.

## Where things are

[CONTRIBUTING.md](CONTRIBUTING.md) indexes every document, including which to
read before changing the plugin's skills, hooks or agents.
