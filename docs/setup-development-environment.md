# Setup Development Environment

<!-- toc -->
**On this page**

- [Toolchain](#toolchain)
- [The iglootools workspace](#the-iglootools-workspace)
- [Loading the plugin from the working tree](#loading-the-plugin-from-the-working-tree)
<!-- tocstop -->

## Toolchain

Install [mise](https://mise.jdx.dev/), then run `mise install` in the
repository. It installs the pinned tools — Python, uv, shellcheck, and the
formatters dprint and rumdl — and the first `mise run` creates `.venv` with the
dev dependencies. VSCode prompts for the extensions in `.vscode/extensions.json`
on opening the repository; `.vscode/settings.json` formats each file on save
with the tool `mise run fmt` uses. `mise run preflight` runs every lint and
test, which is what the `preflight` workflow runs on each pull request;
`mise tasks` lists the rest.

## The iglootools workspace

The `iglootools workspace` commands work on every iglootools project checked out
in one directory, the workspace, such as `~/Workspace/iglootools`, with common's
checkout among them. Set it up once with `iglootools workspace init`, run in
that directory. The first time, nothing provides `iglootools` yet, so run it
through mise, which installs uv if it is missing, and uv, which runs the command
from common's default branch once:

```bash
cd ~/Workspace/iglootools
mise exec uv -- uvx --from git+https://github.com/iglootools/common iglootools workspace init
```

It creates `.iglootools-workspace/`, which marks the workspace and holds the
commands' cache, and sets the workspace itself up as a project
without Python of its own is: a `pyproject.toml` pinning the `iglootools`
command to common's newest release, a `mise.toml` with the tools and uv
settings common's own `mise.toml` has at that release, and the `uv.lock` and
`.venv` that install it. From then on `iglootools` runs from anywhere in the
workspace, as in every project.

It also writes `.claude/settings.json`, which enables the iglootools plugin
from its marketplace, iglootools/common on GitHub, and the language server
plugin every project with Python enables, as each project declares them. A
Claude Code session opened in the workspace itself, to work across the
projects, then gets the guidelines. `iglootools workspace sync` installs both
plugins for the workspace at project scope, as it does for each project. Claude
Code loads them once you accept the trust dialog the first time you open a
session there. Clone every repository of the organization
with:

```bash
iglootools workspace sync
```

Inside a project, `iglootools` is still that project's own: mise sources the
`.venv` of the nearest uv project.

The commands find the workspace from any directory in it, common's checkout
included, by walking up to `.iglootools-workspace/`. That directory is what
marks it: it works wherever the command runs, including in an agent's or an
editor's shell, which does not read your shell profile. Optionally, to point a
shell at another workspace, set `IGLOOTOOLS_WORKSPACE` to an absolute path. It
wins over the directory:

```bash
export IGLOOTOOLS_WORKSPACE=~/Workspace/iglootools
```

A variable that names no directory is an error, not a reason to fall back on the
marker directory. With neither, a workspace command stops and prints the
commands, with the directory above where it ran filled in.

`iglootools workspace sync` keeps the workspace's five files current: each run
brings them to the newest release, rewriting `mise.toml`, `pyproject.toml` and
`.claude/settings.json` whenever they differ, so they are always on the
recommended version. Do not edit them; a change belongs in common, and a
personal setting in `.claude/settings.local.json`. mise applies the `mise.toml`
in every project below it as well, so it holds only what each project sets the
same way.

Every workspace command starts from the organization's list of repositories,
which rarely changes. The commands keep that list in
`.iglootools-workspace/cache/` and reuse it for 7 days. `--cache-ttl` changes
how old it may be (`12h`, `30m`; `0` never reuses it), and `--refresh` lists the
repositories again now, for instance just after one is created.

## Loading the plugin from the working tree

A Claude Code session started in this repository loads the plugin from the
checkout it started in, not from a release: `mise.toml` sets
`CLAUDE_CODE_PLUGIN_DIRS` to the checkout, and Claude Code 2.1.280 or later
loads the plugin from there. Every hook, skill and agent then runs as the branch
has it, under its usual names (`/iglootools:audit-pr`); why is in
[internals.md](internals.md#load-the-plugin-from-the-working-tree-in-commons-own-sessions).

Start `claude` from a shell where mise is activated
(`eval "$(mise activate zsh)"` in your shell profile), so the variable is set.
Check it with:

```bash
mise env | grep CLAUDE_CODE_PLUGIN_DIRS
claude plugin list --json | grep -A3 '"iglootools@inline"'
```

From an editor or a shell without mise, start the session with
`claude --plugin-dir .` instead. Do not install or enable
`iglootools@iglootools-plugins` for this repository: the released copy would
load beside the working tree's, and `mise run lint-plugin-shared` fails on it.

Edits to a `SKILL.md` take effect immediately; changes to hooks, agents or
`.claude-plugin/` need `/reload-plugins`. Validate the manifests with:

```bash
claude plugin validate .
```
