# Usage

How to run the audits and act on their reports, and how to work across every
project at once, for two readers:

- **Anyone working in an iglootools project** with the plugin installed: the
  `/iglootools:audit-*` skills, in the first five sections. In common's own
  checkout they are `/audit-pr`, `/audit-pr-stack` and `/audit-full`.
- **Whoever maintains common, or several projects**: the
  `/audit-consistency-*` skills, which exist only in common's own checkout, and
  the `iglootools workspace` and `iglootools repo` commands.

Installing the plugin is in [installation.md](installation.md), and how the
skills and hooks work in [internals.md](internals.md).

The guidelines themselves need nothing run: once the plugin is installed, they
load into each session and are read as a change reaches the files they govern.

**The audits run when you ask for them.** Type one, the `/iglootools:audit-*`
ones or common's `/audit-consistency-*` ones, or ask Claude for it in your own
words, such as "audit this branch before I open the pull request". Each skill's
description tells Claude to start it only when asked: an audit starts several
agents and takes a while, so when it runs is your call. The plugin's hook only
reminds you, before a pull request is opened, marked ready or merged, that no
audit report covers the current commit.

<!-- toc -->
**On this page**

- [Audit a branch before review](#audit-a-branch-before-review)
- [Audit a stack of pull requests](#audit-a-stack-of-pull-requests)
- [Audit the whole codebase](#audit-the-whole-codebase)
- [Audit the documentation](#audit-the-documentation)
- [Fix the findings of an audit](#fix-the-findings-of-an-audit)
- [Check the projects against common](#check-the-projects-against-common)
- [Check that your machine has what the commands need](#check-that-your-machine-has-what-the-commands-need)
- [Work across the projects with `workspace` and `repo`](#work-across-the-projects-with-workspace-and-repo)
<!-- tocstop -->

## Audit a branch before review

On the branch, with its commits made (uncommitted changes are not audited):

```text
/iglootools:audit-pr
/iglootools:audit-pr origin/release-2.x
/iglootools:audit-pr skip:perf,deps
```

The base is the pull request's, or the default branch, unless you name one.
`only:` and `skip:` take the category IDs in
[audit.md](../guidelines/review/audit.md#categories). The reply gives the
summary and the path of the report, such as
`.iglootools/audits/20261114T093012Z-pr-feat-sync-retries.md`.

When the branch has an open pull request, the audit also posts its findings on
it as a comment, one checkbox per finding, and the report gives the comment's
link. This needs `gh`, logged in.

When Claude opens a pull request, marks it ready or merges it with no report for
the current commit, it says so. It does not stop the command.

## Audit a stack of pull requests

When pull requests are stacked, each based on the branch of the one below it,
audit them all at once, from any branch of the stack:

```text
/iglootools:audit-pr-stack
/iglootools:audit-pr-stack 42
/iglootools:audit-pr-stack feat/sync-retries skip:perf
```

The stack is every open pull request below and above the one named, or the
current branch's. Each is audited against the pull request below it, as
`/iglootools:audit-pr` would audit it alone, and gets its own report, named as
`audit-pr` names it, and its own comment on the pull request. Ask for fixes by
pull request and ID: `fix sec-1 in #42`.
A branch that was not rebased after the one below it was rewritten stops the
audit until the stack is restacked.

## Audit the whole codebase

```text
/iglootools:audit-full
/iglootools:audit-full src/nbkp/sync only:bug,err
```

It audits the committed `HEAD`, or the paths given, for every category but
`hist`, and writes `.iglootools/audits/<timestamp>-full.md`.

## Audit the documentation

Every audit covers the documentation, unless you leave it out. To audit nothing
else, pass `only:doc`:

```text
/iglootools:audit-full only:doc
/iglootools:audit-full docs/usage.md only:doc
/iglootools:audit-pr only:doc
/iglootools:audit-full only:doc-acc
```

`doc` stands for three categories, which you can also name one by one:

- `doc-acc`: what the documents say is true of the code.
- `doc-comp`: the documents cover what the code does.
- `doc-conf`: each document follows the guidelines for its kind.

`audit-pr` also checks the documents the change should have updated and did not.
How each category is reviewed is in
[audit.md](../guidelines/review/audit.md#review-documentation-for-conformance-completeness-and-accuracy).

## Fix the findings of an audit

Ask for them by ID, category or severity, in the conversation that ran the audit
or one that reads the report:

```text
fix sec-1 and err-2
fix all arch
fix every high
```

Each fix updates the finding's status in the report and, once pushed, checks its
box in the pull request's comment. How each fix is committed, and how a finding
you disagree with is answered, is in
[audit.md › Fixing findings](../guidelines/review/audit.md#fixing-findings).

## Check the projects against common

**Common only.** These skills belong to common's repository, not to the plugin:
they are under its `.claude/`, so they exist in a session opened in common's
checkout and nowhere else, and carry no `iglootools:` prefix. A project that
installs the plugin does not get them.

Run them every so often, so a divergence between the projects and common stays
a decision rather than an accident, and what the projects repeat moves into
common. One skill per area:

```text
/audit-consistency-guidelines
/audit-consistency-build
/audit-consistency-build nbkp photree only:dup,promote
```

1. Check out each project beside common (`~/Workspace/iglootools/<project>`), on
   its default branch and pulled: `iglootools workspace checkouts sync` does
   both when common is in the workspace. A project on another branch or with
   uncommitted changes is still audited, and flagged in the report.
2. Run the skill. Name projects to narrow it; `only:` and `skip:` take
   `conflict`, `stale`, `dup`, `promote` and `diverge`, defined in the
   [`consistency-auditor` agent](../.claude/agents/consistency-auditor.md#categories).
3. Read the report, `.iglootools/audits/<timestamp>-consistency-<area>.md` in
   common's checkout. Its "By repository" table lists the findings each checkout
   has to fix.
4. Ask for fixes by ID, category or repository: `fix conflict-1`,
   `fix all dup in nbkp`. Each repository's fixes are a branch and a pull
   request in its own checkout.

A `promote` lands in three steps: add the rule or setting to common, release it
and adopt the release everywhere, as
[releasing-and-publishing.md](releasing-and-publishing.md#releasing) shows,
and only then remove each project's copy, so no project is ever without it.

## Check that your machine has what the commands need

`iglootools doctor` checks, in one go, that everything the `iglootools`
commands depend on is there, and changes nothing:

```text
$ uv run --no-sync iglootools doctor
✓ git           /opt/homebrew/bin/git — creates branches, commits and pushes (iglootools repo, common, repo pins adopt, workspace, …)
✓ GitHub token  from gh — calls GitHub's API as you (iglootools repo, common, repo pins adopt, workspace, …)
✓ mise          ~/.local/share/mise/shims/mise — runs the project's tasks, and uv to regenerate uv.lock (iglootools common, repo pins adopt, workspace checkouts sync, …)
✓ claude        /opt/homebrew/bin/claude — validates and tags a release of the plugin, and updates it after an adopt (iglootools common, repo pins adopt, workspace pins adopt)
✓ mise tools    all installed — the tools the project's mise.toml pins, which its tasks run (iglootools doctor --tasks)
✓ dependencies  up to date — the project's environment, installed from its lock files by mise deps (iglootools doctor --tasks)
```

Each line says what the requirement is for and which commands need it. A
missing one is marked `✗`, followed by how to fix it, and the command exits 1.
The GitHub token comes from `GH_TOKEN`, `GITHUB_TOKEN` or `gh auth login`.

Run it on a new machine, or when a command stops on a missing requirement.
Each command already checks its own requirements before its first change, so
`doctor` is never required, only quicker than finding them one command at a
time.

`iglootools doctor --tasks` checks only what the project's checks and mise tasks
need: git, mise, every tool `mise.toml` pins, and dependencies as recent as
their lock files. It prints only the requirements that fail.
`iglootools repo checks preflight` and the family commands (`repo checks lint`,
`fmt`, `gen`, `lock`, `test`) check the same, once per run, before their first
check
([mise.md](../guidelines/project-setup/mise.md#run-the-checks-through-iglootools)).

It is not `iglootools repo checks preflight`, which runs
every lint and test.

## Work across the projects with `workspace` and `repo`

`iglootools` has two scopes for keeping checkouts in line with GitHub
and running the same chore in many projects. They do the same things:

- **`iglootools workspace`** acts on every repository of the iglootools
  organization at once. It needs the workspace: one directory holding a
  checkout of each project, such as `~/Workspace/iglootools`, set up once as
  [setup-development-environment.md](setup-development-environment.md#the-iglootools-workspace)
  shows. It runs from any directory inside it.
- **`iglootools repo`** acts on the one repository you are in (or `--root`),
  and needs no workspace. A command both scopes have does the same in each, with
  the same options.

Every command is `iglootools <scope> <group> <command>`, such as
`iglootools repo checkouts sync`. The groups `docs`, `python`, `commits` and
`github-workflows` are `repo`'s alone: across the projects, their work is a
check (`workspace checks gen`), or is done in one project at a time. What the
other commands do:

| Command | `workspace` | `repo` | What it does |
|---|---|---|---|
| `checkouts status` | ✓ | ✓ | Shows where each checkout stands: its branch, uncommitted changes, how its default branch compares with origin's, its other branches and worktrees, and its open pull requests. Changes nothing but fetched refs. |
| `checkouts sync` | ✓ | ✓ | Brings each checkout in line with GitHub: clones what is missing (`workspace` only), fetches, switches each clean checkout to the default branch (`--force` stashes uncommitted changes first), fast-forwards it, deletes the branches whose pull request merged, runs `mise install` and `mise deps install` so the tools and dependencies match what the checkout now pins (`--skip-install` leaves them), installs or updates the Claude Code plugins the project enables, and warns when the project's pins on common are behind the newest release or disagree (`--adopt-common` adopts that release first). |
| `checkouts prune-branches` | ✓ | ✓ | Deletes the branches whose pull request merged, on GitHub and locally, and the worktrees Claude Code's agents left with nothing unmerged: what `sync` does to branches, without fast-forwarding, cloning or plugins. |
| `checkouts init` | ✓ | | Sets a directory up as the workspace. |
| `checkouts clone` | ✓ | | Clones the repositories the workspace lacks and fetches the rest; `sync` does this too. |
| `checks preflight` | ✓ | ✓ | Runs every lint and test, or with `--quick` every lint and the fast tests. `workspace` runs `iglootools repo checks preflight` in each project, through the iglootools it locks. |
| `checks lint`, `fmt`, `gen`, `lock`, `test` | ✓ | ✓ | Runs that family of checks, or the one named after it (`checks lint types`), each project through the iglootools it locks; one without the check is skipped. |
| `checks list` | ✓ | ✓ | Lists each project's checks by family, with the guideline sections each one enforces and the tracked files it reads and how many, then the tracked files no check reads, by type; `--files` names the files, and `-o json` gives it all to a script. A check with no fixed set of files, such as a test suite, says so. |
| `project run <task>` | ✓ | ✓ | Runs one of the project's own mise tasks, such as `demo`, in each project's own environment. |
| `project clean` | ✓ | ✓ | Deletes what development leaves behind: build artifacts, caches and bytecode. `-n` lists it first. |
| `demo publish` | ✓ | ✓ | Uploads the latest release's demo to asciinema.org and links the README to it, through a pull request merged once green. Records the demo first when CI kept no recording of the release, and does nothing when the README already shows it. |
| `pull-requests watch-ci <pr>` | | ✓ | Waits for a pull request's checks without merging it, a draft included, and stops at the first failure with the command that shows each failed job's log. `-n` looks once, without waiting. |
| `pull-requests merge-when-green <pr>` | | ✓ | Merges a pull request once every check has passed, deletes its branch, and leaves this checkout on an up-to-date default branch. |
| `pull-requests ship` | | ✓ | Takes the commits checked out to the default branch: names a branch after the commit when they are on the default branch (a branch of any other name ships only when `--branch` confirms it), rebases, pushes, opens the pull request, then does what `merge-when-green` does. For a mechanical change, such as a version bump; `--no-merge` stops at the pull request. |
| `pull-requests renovate` | ✓ | ✓ | Lists the open Renovate and Dependabot pull requests, the dependencies each updates (the first few; `-o json` gives them all) and what merge-when-green would do with each; `--merge` merges the ones it would not refuse, and when GitHub's API rate limit is used up, says so and waits for it to reset. |
| `pull-requests renovate-dry-run` | ✓ | ✓ | Lists the updates Renovate would propose from each checkout, `renovate.json` as edited, writing nothing. Each project's own Renovate looks them up. |
| `pins adopt` | ✓ | ✓ | Moves each project's pins on iglootools/common to a release, with the fixes and generated files it brings, through a pull request merged once green. |
| `pins lint` | ✓ | ✓ | Fails when a project's pins on iglootools/common disagree; `workspace` also says which release each project pins. |
| `setup lint` | ✓ | ✓ | Fails when a project's own files break a rule of the project-setup guidelines: its tasks, how uv and mise install its environment, its Python, versioning and packaging settings, how ruff, import-linter, dprint, rumdl and the editor are configured, its file tasks, `.gitignore`, the files it must not keep, Renovate presets, plugins. `--fix` corrects what has one right result, and says why it leaves the rest; `-n` only shows it. |
| `github-settings apply` | ✓ | ✓ | Sets the GitHub settings every repository shares (rulesets, Dependabot, private vulnerability reporting, a read-only workflow token) where they differ, and checks the Renovate apps and secrets, and that published images are public; `-n` only reports, failing if anything differs, and `--audit` also prints the `gh api` commands that would set them, to read or run yourself. Needs admin. |

A typical round across every project:

```bash
uv run --no-sync iglootools workspace checkouts status       # where every checkout stands
uv run --no-sync iglootools workspace checkouts sync -n      # what sync would do
uv run --no-sync iglootools workspace checkouts sync         # clone, update, prune, install, plugins
uv run --no-sync iglootools workspace checks preflight
uv run --no-sync iglootools workspace pull-requests renovate --merge
```

Swap `workspace` for `repo` to do the same in the current repository alone.

- **Start with `status`**: it shows where every checkout stands, and changes
  nothing but fetched refs.
- **`sync` never discards work.** It switches a clean checkout to the default
  branch from any branch. A branch that has not merged stays, and sync warns
  that it left it. A checkout with uncommitted changes stays where it is.
  `--force` stashes the changes, then switches, and says how to get them back.
  A branch with commits its default branch lacks is never deleted. It prints
  only warnings and problems; `-v` also lists what it did and every branch and
  worktree it kept. Restart Claude Code, or run `/reload-plugins`, in a project
  whose plugins it changed.
- **`sync` warns about old pins on common, and leaves them.** With
  `--adopt-common`, it first runs `pins adopt` for the newest release, which
  merges a pull request in each project once green, then syncs the result. It
  runs that release's own `iglootools`, through `uvx`, since the one installed
  may not know what the release renames or generates. A checkout that is not at
  origin's default branch is not checked: its pins may be old only because its
  branch is.
- **`workspace checkouts sync` also updates the workspace itself**, keeping its
  own `iglootools` on common's newest release
  ([setup](setup-development-environment.md#the-iglootools-workspace)).
- **`project run`** writes each project's output to a log and shows the end of a
  failing one.

Each command takes `--help`, and
[iglootools-usage.md](../guidelines/iglootools-usage.md) lists every command
of the `iglootools` tool.
