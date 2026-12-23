# IDE Guidelines

Editor configuration: `.vscode/`, a `*.code-workspace` and
`[tool.ty.environment]`. Read it before changing any of them, or when the editor
and the tasks disagree about a file. The Claude Code side is in
[claude-code.md](claude-code.md), and the toolchain the editor points at in
[python-tooling.md](python-tooling.md).

<!-- toc -->
**On this page**

- [Pin the venv for ty in `[tool.ty.environment]`](#pin-the-venv-for-ty-in-tooltyenvironment)
- [VSCode](#vscode)
  - [Commit the extension set to `.vscode/extensions.json`](#commit-the-extension-set-to-vscodeextensionsjson)
  - [Recommend ty's extension, and turn Pylance off](#recommend-tys-extension-and-turn-pylance-off)
  - [Install the recommended extensions in the dev container](#install-the-recommended-extensions-in-the-dev-container)
  - [Format on save with the tools the tasks run](#format-on-save-with-the-tools-the-tasks-run)
  - [Check the in-project venv into `.vscode/settings.json`](#check-the-in-project-venv-into-vscodesettingsjson)
  - [Never let `hverlin.mise-vscode` write `.vscode/settings.json`](#never-let-hverlinmise-vscode-write-vscodesettingsjson)
  - [Restart ty's server after changing the interpreter or `[tool.ty]`](#restart-tys-server-after-changing-the-interpreter-or-toolty)
  - [Keep projects apart in a multi-root workspace with per-project settings](#keep-projects-apart-in-a-multi-root-workspace-with-per-project-settings)
- [Rationale](#rationale)
  - [Never let `hverlin.mise-vscode` write `.vscode/settings.json`](#never-let-hverlinmise-vscode-write-vscodesettingsjson-1)
  - [Keep projects apart in a multi-root workspace with per-project settings](#keep-projects-apart-in-a-multi-root-workspace-with-per-project-settings-1)
<!-- tocstop -->

## Pin the venv for ty in `[tool.ty.environment]`

Pin the project's virtualenv in `pyproject.toml`:

```toml
[tool.ty.environment]
python = ".venv"
```

**Why:** with nothing configured, ty takes the environment `VIRTUAL_ENV` names,
then a `.venv` at the project root, then the `python` on `PATH`. A language
server spawned by an editor inherits whatever environment it was started with,
and a shell with another project's venv active would send ty to the wrong
dependencies. The pin wins over `VIRTUAL_ENV`, so every consumer checks against
the project's own `.venv`.

**Checked by:** `lint-setup` (`ty-config`).

- It is for a Python project, as [python-tooling.md](python-tooling.md)'s
  opening defines it.

- The setting serves every consumer at once: ty's VSCode extension, the
  Claude Code ty server, the CLI and CI. It is relative to the project root,
  wherever ty runs from.

- The Python version is not set here: ty reads `requires-python`'s floor, as
  [python-tooling.md](python-tooling.md#name-the-version-in-the-three-places-that-pin-it)
  describes.

- Verify it the way a language server sees it, with the venv off `PATH` and
  another one active:

  ```bash
  env VIRTUAL_ENV=/elsewhere PATH=/usr/bin:/bin ./.venv/bin/ty check -vv 2>&1 | grep site-packages
  ```

  Expect `.venv/lib/python<X.Y>/site-packages` in the project, and no other.

## VSCode

### Commit the extension set to `.vscode/extensions.json`

Recommend every extension a committed setting depends on, as common's
[.vscode/extensions.json](../../.vscode/extensions.json) does.

**Why:** a setting whose extension is absent is not an error but a silent
no-op, and a fresh clone is prompted for the extensions only if they are
listed.

**Checked by:** `lint-setup` (`formatter-recommended`, `extension-recommended`).

| Extension | Needed for | Consequence if missing |
|---|---|---|
| `ms-python.python` | every Python project | no test discovery, debugger, or terminal activation |
| `astral-sh.ty` | every Python project | the language server and the type checker, reading `[tool.ty]` as `lint-types` does. Without it there is no completion, go-to-definition or type error in the editor |
| `ms-python.vscode-python-envs` | projects committing `python-envs.*` settings | the committed `pythonProjects` entry does nothing |
| `charliermarsh.ruff` | projects using ruff | `editor.defaultFormatter` names it, so format-on-save silently stops |
| `hverlin.mise-vscode` | projects using mise | `mise.enable` has no reader; tasks and tool versions stop surfacing |
| `tombi-toml.tombi` | every project with TOML, which is all of them | no validation of `pyproject.toml` and the other TOML files it has schemas for |
| `dprint.dprint` | projects with a `dprint.json` ([formatting.md](formatting.md)) | format-on-save stops for JSON, TOML and YAML |
| `rvben.rumdl` | projects with a `.rumdl.toml` | no Markdown lint findings in the editor, and format-on-save stops for Markdown |

- `iglootools repo lint-setup` fails a formatter `.vscode/settings.json` names,
  as `editor.defaultFormatter` in any language block, that
  `.vscode/extensions.json` does not recommend (`formatter-recommended`), and a
  `.vscode/extensions.json` missing `hverlin.mise-vscode`, `tombi-toml.tombi`,
  `dprint.dprint`, `rvben.rumdl` or `charliermarsh.ruff` where the table above
  needs it (`extension-recommended`).

### Recommend ty's extension, and turn Pylance off

A Python project recommends `astral-sh.ty`, not `ms-python.vscode-pylance`, and
commits the Python extension's language server off:

```json
{
    "python.languageServer": "None"
}
```

**Why:** the editor then reports the types `lint-types` reports, from the same
`[tool.ty]`. Pylance is pyright underneath, with its own settings, so it would
flag what CI passes and miss what CI fails. ty's extension sets
`python.languageServer` to `"None"` as its default, but a user setting that
picks Pylance wins over a default, and two servers would answer every hover and
report every error twice. The committed value wins over the user's.

**Checked by:** `lint-setup` (`ty-extension`).

- `ms-python.python` stays: it runs the tests, the debugger and the
  interpreter selection, none of which needs a language server.
- ty's extension runs the `ty` installed in the selected interpreter's
  environment, or in the venv `[tool.ty.environment]` names
  (`ty.importStrategy` `fromEnvironment`), so the editor uses the version
  `uv.lock` pins. It falls back to `PATH`, then to the one it bundles, before
  `.venv` exists.
- `iglootools repo lint-setup` checks both files (`ty-extension`), and
  `iglootools repo adopt-common` moves a project from Pylance to ty.

### Install the recommended extensions in the dev container

A project with a `.devcontainer/devcontainer.json` lists under
`customizations.vscode.extensions` exactly what `.vscode/extensions.json`
recommends, and sets no `customizations.vscode.settings`:

```jsonc
"customizations": {
  "vscode": {
    // Mirrors .vscode/extensions.json, which lint-setup checks.
    "extensions": ["hverlin.mise-vscode", "tombi-toml.tombi", "dprint.dprint", "rvben.rumdl"]
  }
}
```

**Why:** a container installs its own list and does not offer the
recommendations, so an extension recommended but not listed is missing there,
and the settings that name it silently do nothing: alberta-hiking-resources'
format-on-save did nothing in Codespaces until its container installed dprint
and rumdl. The container opens the workspace, so `.vscode/settings.json`
applies inside it already; settings repeated in `devcontainer.json` could only
drift from it.

**Checked by:** `lint-setup` (`devcontainer-extensions`,
`devcontainer-settings`).

- `iglootools repo adopt-common` rewrites the list in the adopt pull request
  where it differs, in place: it adds each missing recommendation after the last
  entry, removes what nobody recommends, and keeps the file's comments.
- `iglootools repo lint-setup` checks both (`devcontainer-extensions`,
  `devcontainer-settings`). An extension only the container needs, or a setting
  only it can carry, takes a `// iglootools: ignore=<rule> <reason>` comment on
  its line or the line above.

### Format on save with the tools the tasks run

In `.vscode/settings.json`, name for each language the formatter the `fmt` task
runs, and turn on `formatOnSave`:

**Why:** several extensions format the same file (tombi and dprint both format
TOML, and VSCode has built-in JSON and Markdown formatters), so a file saved in
the editor passes `lint-fmt` only if the editor uses the task's formatter.
Without `formatOnSave` they run only on **Format Document**.

**Checked by:** `lint-setup` (`format-on-save`).

- tombi stays for validation, which dprint does not do.

- `iglootools repo lint-setup` fails a language whose files the `fmt` task
  formats with another formatter, or without `formatOnSave`
  (`format-on-save`): JSON, JSONC, TOML, YAML and Dockerfiles with dprint,
  Markdown with rumdl, and Python with ruff.

- **Where another tool formats the code, turn `formatOnSave` on per language.**
  In a Nuxt project ESLint's stylistic rules own `.vue` and `.ts`, and a global
  `formatOnSave` would let Volar format them against those rules:

  ```json
  {
      "[yaml]": { "editor.defaultFormatter": "dprint.dprint", "editor.formatOnSave": true },
      "[markdown]": { "editor.defaultFormatter": "rvben.rumdl", "editor.formatOnSave": true }
  }
  ```

### Check the in-project venv into `.vscode/settings.json`

Commit the interpreter and the environment manager, with `envManager` set to
`ms-python.python:venv`:

```json
{
    "python.defaultInterpreterPath": "${workspaceFolder}/.venv/bin/python",
    "python-envs.pythonProjects": [
        {
            "path": ".",
            "envManager": "ms-python.python:venv"
        }
    ]
}
```

**Why:** these are what the rest of the Python extension reads (test discovery,
the debugger, the environment new terminals activate), instead of each developer
running **Python: Select Interpreter**. A committed `ms-python.python:system`
would point everyone who clones at the system interpreter.

**Not checked:** a check is not written yet: it would read the interpreter and
`envManager` from `.vscode/settings.json` where there is a `uv.lock`.

- **Both Python extensions find `.venv` on their own**; the pin makes the
  choice explicit and wins over an interpreter a developer set in their user
  settings. Each also accepts the environment directory and looks for
  `bin/python` in it, but the interpreter is the value both document.
- **`.venv` exists once `mise install` has run**, through the `postinstall`
  hook
  [python-tooling.md › Create `.venv` on `mise install`](python-tooling.md#create-venv-on-mise-install-with-a-postinstall-hook)
  sets up. Opened before that, the window has no interpreter to select:
  reload it after the install.
- **Leave `packageManager` out.** `ms-python.vscode-python-envs` (checked at
  1.36.0) registers no uv package manager, and naming another tool would point
  at one the project does not use. The default, `:pip`, drives only the
  extension's install and uninstall UI. Add it once the extension registers uv.

### Never let `hverlin.mise-vscode` write `.vscode/settings.json`

Commit `"mise.configureExtensionsAutomatically": false`. Where a committed
setting needs a tool mise installs, point it by hand at the symlink the
extension keeps under `.vscode/mise-tools/`, and turn the symlinks on:

```json
{
    "mise.enable": true,
    "mise.configureExtensionsAutomatically": false,
    // Only where a setting below points at .vscode/mise-tools/.
    "mise.configureExtensionsUseSymLinks": true,
    "debug.javascript.defaultRuntimeExecutable": {
        "pwa-node": "${workspaceFolder}/.vscode/mise-tools/node"
    }
}
```

**Why:** automatic configuration writes a key into the committed file for every
installed extension whose tool `mise.toml` lists, so opening the project changes
it, differently on each machine, and some of those keys are absolute paths into
one person's home directory.
[Rationale](#never-let-hverlinmise-vscode-write-vscodesettingsjson-1)

**Checked by:** `lint-setup` (`gitignore-entry`, `mise-writes-settings`).

- **The explicit `false`** also overrides a developer who turned automatic
  configuration on in their user settings.
- **With automatic configuration off and the symlinks on**, the extension still
  creates and updates each symlink, and writes no setting. The path is
  relative to `${workspaceFolder}`, and the symlink behind it is per machine.
- **Ignore `.vscode/mise-tools/` in the committed `.gitignore`**, not only in
  `.git/info/exclude`, as
  [repository.md › the committed `.gitignore`](repository.md#ignore-os-and-editor-cruft-and-generated-iglootools-output-in-the-committed-gitignore)
  describes: the symlinks are per machine, and the extension's documentation
  makes this a condition of sharing the settings file. `iglootools repo
  lint-setup` checks it (`gitignore-entry`).
- **A tool the project installs with uv**, such as ruff or ty, needs no
  setting: its extension finds it in the selected interpreter's environment.
- `iglootools repo lint-setup` fails a `.vscode/settings.json` without the
  `false` (`mise-writes-settings`).

### Restart ty's server after changing the interpreter or `[tool.ty]`

Use **ty: Restart server**, or **Developer: Reload Window** after changing the
interpreter.

**Why:** a running server keeps serving diagnostics from the configuration it
started with.

**Not checked:** it concerns a running editor on a person's machine, which no
file records.

### Keep projects apart in a multi-root workspace with per-project settings

Rely on the per-project mechanisms below to keep projects apart, never commit
settings mise-vscode generates into a `.code-workspace` file, and repeat
`"mise.enable": true` in its `settings` block.

| Consumer | Mechanism | Scope |
|---|---|---|
| ty: CLI, CI, the editor, Claude Code's LSP | `[tool.ty.environment] python` in each `pyproject.toml` | per project, with no VSCode involvement |
| test discovery, debugger | `python.defaultInterpreterPath` in the folder's own `.vscode/settings.json` | `machine-overridable`, so a folder value overrides the workspace one |
| terminals and tasks | `uv run --no-sync <tool>` for a tool in the project's environment, which resolves from the project root and ignores `PATH`; `mise exec -- <tool>` for one mise installs; a bare name only in an interactive, mise-activated terminal with no other virtualenv active | per invocation |

**Why:** every `mise.*` setting is window-scoped, so a folder's value is ignored
in a multi-root window, and the extension, when configuring automatically,
writes one folder's tools into the workspace file, where they apply to every
folder.
[Rationale](#keep-projects-apart-in-a-multi-root-workspace-with-per-project-settings-1)

**Not checked:** it concerns the `.code-workspace` file, which lives outside the
repository.

- The workspace file is a view onto projects, not a place for any one project's
  toolchain.
- A folder's own symlinks are not created in a multi-root window, since
  `configureExtensionsUseSymLinks` is window-scoped too: a setting pointing at
  one works when the project is opened on its own.

## Rationale

### Never let `hverlin.mise-vscode` write `.vscode/settings.json`

Read in `hverlin.mise-vscode` 1.32.0. Automatic configuration covers every
extension of its registry that is installed and whose tool the project's mise
configuration lists, with keys that depend on the machine:

- **`ms-vscode.js-debug`**, built into VSCode, is configured from `node`, which
  every iglootools project lists for Renovate: opening any of them adds
  `debug.javascript.defaultRuntimeExecutable`.
- **`timonwong.shellcheck`** adds `shellcheck.executablePath`, only on the
  machines that have the extension.
- **`ms-python.python`** gets mise's `VIRTUAL_ENV`, the environment directory,
  or, before `.venv` exists, mise's own interpreter, which has none of the
  project's dependencies.
- **`biomejs.biome`, `oxc.oxc-vscode` and `denoland.vscode-deno`** get absolute
  `~/.local/share/mise/installs/…` paths whatever
  `configureExtensionsUseSymLinks` says, which is why upstream keeps the first
  two in its default ignore list.

An ignore list fenced these in one at a time, had to repeat upstream's defaults
because supplying it replaces them, and missed each extension the registry
added since, as `ms-vscode.js-debug` shows.

### Keep projects apart in a multi-root workspace with per-project settings

Checked against `hverlin.mise-vscode` 1.23.0: every `mise.*` key, `mise.enable`
and all four `configureExtensions*` keys included, declares the default `window`
scope. VSCode reads window-scoped settings from user, remote and workspace
settings only, so a project that commits `"mise.enable": true` configures itself
as a single root and nothing when it is one folder among several.

The extension resolves a single current folder (chosen with **mise: Select
workspace folder**, defaulting to `workspaceFolders[0]`) and writes the
generated keys at `ConfigurationTarget.Workspace`, which in a multi-root window
is the `.code-workspace` file, with paths relative to an unqualified
`${workspaceFolder}`. On a seven-folder workspace, that sent all seven to
`${workspaceFolder}/.vscode/mise-tools/python`, which only the first folder had,
and whose symlink pointed at a global interpreter rather than any project's
`.venv`.
