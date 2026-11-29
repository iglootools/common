# Building and Testing

<!-- toc -->
**On this page**

- [Lints and tests](#lints-and-tests)
<!-- tocstop -->

## Lints and tests

`mise run preflight` runs every lint and test, which is what the `preflight`
workflow runs on each pull request, and `mise run preflight-quick` the same with
only the fast tests (here, every test). `mise tasks` lists the rest. Tasks come
in families: `fmt*`, `toc` and `project-hooks` rewrite files, `lint*` fail
without writing, and `lint` runs every one of them.

`mise run lint-renovate` validates `renovate.json` and the presets with
Renovate's own validator, and `mise run renovate-dry-run` lists the updates
Renovate would propose from this checkout, writing nothing; see
[dependency-automation.md](../guidelines/project-setup/dependency-automation.md#validate-and-preview-the-config-with-renovate-itself).

`mise run fmt` formats every file: ruff the Python, dprint the JSON, TOML and
YAML, rumdl the Markdown. `lint-fmt` and `lint-markdown` fail on a file it would
change, so run it after editing anything. The tools and their configuration are
described in [formatting.md](../guidelines/project-setup/formatting.md).

Each guideline file (`guidelines/philosophy.md` among them), `README.md` and
each file under `docs/` open with a table of contents between `<!-- toc -->` and
`<!-- tocstop -->`. Do not edit it by hand: after adding, renaming or removing a
`##` or `###` heading, run `mise run toc` to regenerate every list.
`mise run lint-toc` fails on a list that is out of date. To give a new file one,
run `mise run toc --add <file>`.

The script's tests are in `tests/` and run with `mise run test`. The expected
anchors in them come from
[github-slugger](https://github.com/Flet/github-slugger), which reproduces
GitHub's rules: when a heading's anchor seems wrong, compare against it again
rather than editing the expected values.

What CI runs, and the GitHub settings the repository depends on, are in
[continuous-integration.md](continuous-integration.md).
