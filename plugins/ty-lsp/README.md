# ty-lsp

Runs [ty](https://docs.astral.sh/ty/)'s language server, `ty server`, for Claude
Code, so Claude resolves Python symbols through the import graph and sees ty's
diagnostics after each edit. The official marketplace has no ty plugin, only
`pyright-lsp`.

The plugin starts `ty` from `PATH`. In an iglootools project, ty is a dev
dependency, and mise puts the project's `.venv/bin` on `PATH` in an activated
shell, so Claude Code started from there runs the project's own ty. ty reads
`[tool.ty]` in each project's `pyproject.toml`, the pinned venv included.

Enable it at project scope, as
[claude-code.md](../../guidelines/project-setup/claude-code.md) describes:

```bash
claude plugin install ty-lsp@iglootools-plugins --scope project
```
