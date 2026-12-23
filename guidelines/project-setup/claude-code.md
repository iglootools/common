# Claude Code Guidelines

Claude Code's own configuration: `.claude/settings.json` and the plugins a
project enables, and how Claude finds code with them. Read it before changing
either, and before searching a project's code for a symbol. The editor half is
in [ide.md](ide.md): VSCode and Claude each run their own ty server, from the
same `[tool.ty]`, so a stale diagnostic on one side says nothing about the
other.

<!-- toc -->
**On this page**

- [Install ty-lsp at project scope wherever there is Python, never at user scope](#install-ty-lsp-at-project-scope-wherever-there-is-python-never-at-user-scope)
- [Find a symbol with the language server, and text with grep](#find-a-symbol-with-the-language-server-and-text-with-grep)
- [Commit `.claude/settings.json` so the team gets the plugins](#commit-claudesettingsjson-so-the-team-gets-the-plugins)
- [Restart the session after changing `[tool.ty]`, and never kill the server](#restart-the-session-after-changing-toolty-and-never-kill-the-server)
<!-- tocstop -->

## Install ty-lsp at project scope wherever there is Python, never at user scope

Every iglootools project that contains or manages Python code enables ty-lsp,
from common's marketplace, in its committed `.claude/settings.json`, and no
machine installs it at user scope:

```bash
claude plugin install ty-lsp@iglootools-plugins --scope project
claude plugin uninstall ty-lsp@iglootools-plugins --scope user  # once per machine
```

**Why:** Claude then resolves symbols through the import graph instead of
grepping for names, which matters wherever the same name appears in several
modules. Installed at user scope instead, the plugin starts a language server
in every session, Python or not, and hides a project that does not enable it:
the project works on the machine that has the user install and nowhere else.

**Checked by:** `lint-setup` (`claude-plugin`).

- A project contains or manages Python code when it has a `pyproject.toml`, if
  only to lock the `iglootools` command, or tracks a `.py` file. That is wider
  than a Python project as [python-tooling.md](python-tooling.md)'s opening
  defines it, which builds a package.
- `iglootools repo lint-setup` fails such a project when its
  `.claude/settings.json` does not enable it (`claude-plugin`), and
  `iglootools repo adopt-common` adds it to one that does not, in the adopt pull
  request, with common's marketplace under `extraKnownMarketplaces`.
  lint-setup also reports a project that still enables pyright-lsp, and adopt
  removes it.
- `iglootools repo sync` and `workspace sync` install it for each project that
  enables it, and `workspace sync` for the workspace itself, at project scope,
  and warn when it is also installed at user scope, with the command that
  removes it. They do not remove it themselves: the user scope is the person's,
  not the project's.
- It provides go-to-definition, find-references, hover types, symbol search and
  call hierarchy, and pushes diagnostics into Claude's context after each edit.
- **It starts `ty server` from `PATH`**: the project's `.venv/bin` in a
  mise-activated shell, so Claude Code started from one runs the version
  `uv.lock` pins. Started elsewhere, it finds no `ty` and `/plugin` lists the
  error. A project with no Python package has no `ty` in its environment
  unless it adds one.
- **The official marketplace has no ty plugin**, only pyright-lsp, which a
  project no longer enables: Claude Code keeps the first server registered for
  `.py` files, so pyright-lsp would hide ty-lsp and report pyright's
  diagnostics, not the ones CI checks.
  [ADR-009](../../docs/architecture-decision-record.md#adr-009--type-check-with-ty-every-rule-an-error-instead-of-pyright)
  records the choice. Uninstall pyright-lsp where a machine has it.
- Resolution stays per project in a session rooted outside the project, as
  long as the project pins its venv as
  [ide.md](ide.md#pin-the-venv-for-ty-in-tooltyenvironment) describes:
  `goToDefinition` from a parent directory reached a dependency in the
  project's own `.venv`. Whether one server keeps several projects' venvs
  apart is not yet confirmed.

## Find a symbol with the language server, and text with grep

Answer symbol questions through the project's language server: where something
is defined, what references or calls it, what type it returns, what a module
contains. Use `grep` or a glob for what is not a resolvable symbol: string
literals, configuration keys, YAML and TOML, comments, filenames, or a name that
may not resolve at all.

**Why:** these projects reuse short names across modules, so only the import
graph tells which one a reference means; a text match finds them all.

**Not checked:** it is a step of how a session searches the code, which no file
records.

- The server does not descend into installed dependencies (`site-packages`,
  `node_modules`), so a third-party definition is read from the file directly.

## Commit `.claude/settings.json` so the team gets the plugins

`--scope project` writes `enabledPlugins` into the repository's
`.claude/settings.json`. Commit it; only `.claude/settings.local.json` is
ignored.

**Why:** everyone who clones then gets the same plugins. The file is easy to
leave untracked without noticing, since a user-scope install keeps the plugin
working locally.

**Checked by:** `lint-setup` (`claude-plugin`).

- Project plugins load only after the workspace trust dialog is accepted, and
  LSP servers start only once the workspace is trusted.

## Restart the session after changing `[tool.ty]`, and never kill the server

Restart the editor window or the Claude Code session, and let the plugin spawn
the server itself.

**Why:** the server reads `[tool.ty]` at startup. Killed, it is not
respawned: the plugin reports `server is running` for a process that no longer
exists, and every LSP request fails until the session is reloaded.

**Not checked:** it concerns a session on a person's machine, which no file
records.
