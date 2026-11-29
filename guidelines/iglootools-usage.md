# Using the `iglootools` Command

The shared command for the jobs every iglootools project has: merging a pull
request once its checks pass, releasing and adopting common, linting
workflows, regenerating documentation, and working across every repository of
the workspace. Read it when a task may be one of its commands, before writing a
script or a sequence of `git` and `gh` calls for it. Setting the command up in
a project is [iglootools-cli.md](project-setup/iglootools-cli.md).

<!-- toc -->
**On this page**

- [Use the shared command instead of a copied script](#use-the-shared-command-instead-of-a-copied-script)
- [Find a command from its help](#find-a-command-from-its-help)
<!-- tocstop -->

## Use the shared command instead of a copied script

Where `iglootools` has a command for a job, call it rather than keeping a
script in the project.

**Why:** a fix lands once, and a project picks it up by moving one pin.

| Command | For |
|---|---|
| `iglootools docs toc` | the "On this page" lists between `<!-- toc -->` and `<!-- tocstop -->` |
| `iglootools docs cli` | the CLI reference, from the Typer app |
| `iglootools docs depgraph` | the Module Overview in `docs/architecture.md`, from pydeps |
| `iglootools python build` / `clean` | building the sdist and wheel into an emptied `dist/` / deleting build artifacts |
| `iglootools python verify-version` | failing on a wheel that carries the `0.0.0` fallback version |
| `iglootools python dev-version` | the throwaway version a Test PyPI rehearsal publishes |
| `iglootools python reinstall` | rebuilding `.venv` from the lock |
| `iglootools demo record` / `upload` | recording the demo / publishing the newest CI recording |
| `iglootools mise lock-check` | failing when the staged `mise.lock` is stale |
| `iglootools shell lint` | running shellcheck on every tracked shell script |
| `iglootools github lint` | running jactionlint, with shellcheck on each `run:` script, on every tracked workflow, then the rules of [workflows.md](project-setup/workflows.md#lint-every-workflow-with-jactionlint-and-the-iglootools-rules) it has no check for |
| `iglootools github merge-when-green <pr>` | merging a pull request once every check has passed, then deleting its branch, on GitHub and locally |
| `iglootools github prune-branches` | deleting every branch whose latest pull request merged, on GitHub and locally; `-n` shows what it would delete |
| `iglootools github checkout-release` | checking out the release a workflow run builds, or skipping a run that has none (shared workflows, publish) |
| `iglootools github link-report` | keeping one issue open for a lychee report's broken links (the shared link checker) |
| `iglootools repo run [<task>]` | running one of the project's mise tasks (`preflight`, `lint-*`, `test*`, `fmt`, `ci-*`, …) through `mise run`; with no task, listing them by family; `--fix` runs `fmt` before the task (`iglootools repo run --fix preflight`) |
| `iglootools repo sync` / `status` / `renovate` | `workspace sync`, `status` and `renovate` (below) for the repository checked out at `--root` alone, with the same options |
| `iglootools repo adopt-common <version>` | moving every pin on iglootools/common to a release (`--latest` for the newest), through a pull request merged once green, in a temporary worktree that leaves the checkout as it is (`--no-merge` to finish the branch by hand) |
| `iglootools repo lint-common-pins` | failing when the pins on common disagree, or `adopt` would miss one |
| `iglootools common release <version>` | cutting a release of common: the version bump merged once green, then both tags, in temporary worktrees that leave the checkout as it is (in common only) |
| `iglootools common check-indexes` | failing when a shared guideline is missing from its directory's index (in common only) |
| `iglootools common project-hooks` | generating the hooks in `.claude/settings.json` from the plugin's `hooks/hooks.json`; `--check` fails when they disagree (in common only) |
| `iglootools workspace adopt-common <version>` | adopting a release of common (`--latest` for the newest) in every project of the workspace, in parallel, each in a temporary worktree, after checking all of them, and in the workspace's own `iglootools` |
| `iglootools workspace init` | setting the current directory up as the workspace: its `.iglootools-workspace/` marker and cache, and its own `iglootools` on common's newest release |
| `iglootools workspace clone` | cloning every repository of the organization the workspace lacks, and fetching the rest |
| `iglootools workspace sync` | the workspace's own `iglootools` on common's newest release, `clone`, then each checkout on an up-to-date default branch, merged branches deleted, the Claude Code plugins its project enables installed and current; reports what is left |
| `iglootools workspace status` | a table of every repository: its branch, uncommitted changes, standing against origin, branches, worktrees and open pull requests |
| `iglootools workspace run <task>` | running one mise task in every project at once, each logged, with a pass/fail summary |
| `iglootools workspace renovate` | the open Renovate pull requests across the organization, with what merge-when-green would do; `--merge` merges the ones it would not refuse |
| `iglootools preflight` | checking every program and credential the other commands use, with how to fix what is missing; each subsystem checks its own before its first change |

## Find a command from its help

Start from `uv run --no-sync iglootools --help`, which lists the groups, then
`iglootools <group> --help` for a group's commands, and
`iglootools <group> <command> --help` for one command's options.

**Why:** the help is made from the code, so it describes the version the
project pins, where a document can lag behind it.

- The `repo` commands work on the repository at `--root`; each `workspace`
  command does the same on every repository of the organization at once.
- Each command works on the current directory, or on `--root <dir>`. The
  `docs` commands take `--check`, which fails instead of writing.
