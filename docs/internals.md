# Internals

How the plugin delivers the guidelines to Claude Code: the hook that loads the
guideline indexes, and the audit skills. Installing
it is in [installation.md](installation.md), and running the audits in
[usage.md](usage.md).

<!-- toc -->
**On this page**

- [Indexes always, guidelines on demand](#indexes-always-guidelines-on-demand)
- [Auditing](#auditing)
- [Auditing consistency across the projects](#auditing-consistency-across-the-projects)
- [The hook that loads the indexes](#the-hook-that-loads-the-indexes)
- [How common applies its own guidelines](#how-common-applies-its-own-guidelines)
  - [How common came to load its own plugin this way](#how-common-came-to-load-its-own-plugin-this-way)
  - [Why common does not install its own plugin](#why-common-does-not-install-its-own-plugin)
  - [Why the skills are copied, and how](#why-the-skills-are-copied-and-how)
- [The `iglootools` command](#the-iglootools-command)
  - [Why each command checks its own requirements](#why-each-command-checks-its-own-requirements)
  - [Why the workflow rules read arbitre's facts](#why-the-workflow-rules-read-arbitres-facts)
- [Checking the pins on common](#checking-the-pins-on-common)
  - [Why adopting renames commands](#why-adopting-renames-commands)
  - [What adopting changes, in order](#what-adopting-changes-in-order)
- [Adopting a release everywhere](#adopting-a-release-everywhere)
- [The workspace commands](#the-workspace-commands)
  - [Give repo and workspace the same commands](#give-repo-and-workspace-the-same-commands)
  - [Why sync leaves some checkouts where they are](#why-sync-leaves-some-checkouts-where-they-are)
  - [Why sync installs plugins, not only updates them](#why-sync-installs-plugins-not-only-updates-them)
  - [Why the workspace is set up as a project](#why-the-workspace-is-set-up-as-a-project)
  - [Why run cleans the environment it starts tasks in](#why-run-cleans-the-environment-it-starts-tasks-in)
- [External Commands](#external-commands)
  - [In a checkout](#in-a-checkout)
  - [Shipping a branch](#shipping-a-branch)
  - [Adopting or releasing](#adopting-or-releasing)
  - [Claude Code's plugins](#claude-codes-plugins)
  - [In a project](#in-a-project)
  - [The demo](#the-demo)
  - [Reading only](#reading-only)
<!-- tocstop -->

## Indexes always, guidelines on demand

Every session starts with the guidelines' indexes in context, and none of the
guidelines themselves: `guidelines/README.md` and each directory's `README.md`,
each a table of which file to read for which change. The agent reads a
guideline when a change matches its row, `coding/general.md` for any code
change and `coding/git.md` before committing among them, and it reads the whole
file. A session pays for the indexes and for the files its work reaches, not for
every rule.

The indexes are the only route, for people and agents alike: no skill or table
in the plugin repeats them, so a trigger is written once, in the row that
carries it. That is why a row names the files or the change precisely enough to
recognize it, and why `iglootools repo checks lint guideline-indexes` fails on a
file missing from its directory's index. Why the plugin went this way, rather
than loading the coding guidelines in full or routing through a skill, is
[ADR-005](architecture-decision-record.md#adr-005--load-only-the-guideline-indexes-into-every-session).

Guidance that is not a rule, such as when to read which file, goes in the
hook's own header rather than in a guideline, since a guideline is written for
a person.

## Auditing

`audit-pr`, `audit-pr-stack` and `audit-full`, run as [usage.md](usage.md)
shows, each split the categories in
[guidelines/review/audit.md](../guidelines/review/audit.md) across parallel
`auditor` agents, send the `critical` and `high` findings to a second auditor
that tries to disprove them, and write a Markdown report to
`.iglootools/audits/`. Claude may start them, so a user can ask for an audit
in their own words, but each description tells it to wait to be asked, because
an audit starts several agents and costs accordingly.
Each skill holds only how it finds its scope and splits its work; the steps
they share are runbooks under [audit/](../audit/), which a skill follows and
amends: [assemble-report.md](../audit/assemble-report.md), for running the
auditors and writing the report, followed by all three, and
[branch-range.md](../audit/branch-range.md), for auditing one branch's range
with its commit history, followed by `audit-pr` and `audit-pr-stack`. A step
two skills need goes there, never into both.

`audit-pr` and `audit-pr-stack` also post each report's findings on its pull
request, as a checklist the fixes check off. The report stays the source: the
comment is written from it, carries its file name in a hidden marker, and is
edited only to check a box. It is posted with `--body-file` rather than inline,
because its titles and scenarios are text from the code and would otherwise
pass through the shell. `audit-full` posts nothing, as it has no pull request.

The skills run in the main conversation rather than in a subagent of their own,
for two reasons. The findings have to be in the conversation that will fix them.
And the fan-out needs no nested delegation when the main conversation starts the
auditors itself.

`audit-pr-stack` audits each pull request of a stack against the one below it
and writes one report per pull request, so each keeps the `audit-pr` layout,
its own IDs and its own `Scope:` line. Each pull request other than the one
checked out is audited in a detached worktree under `.iglootools/worktrees/`,
because the auditors read files and run checks from the directory they are
given, and switching the checkout would disturb whoever works in it. A problem
an upper pull request inherits from a lower one is moved to the lower one's
report, so it is fixed once, in the commit that introduced it.

The auditors do not see what the `SessionStart` hook emits, because a subagent
does not receive it, so the `auditor` agent's instructions list the guidelines
it reads. Every subagent, the auditors included, gets
[hooks/brief-subagent.sh](../hooks/brief-subagent.sh) instead, a
`SubagentStart` hook. It gives the paths of the indexes and of the project's
guidelines entry file, not their text, which would come close to the 10,000
characters Claude Code keeps of a hook's context, and asks the subagent to read
them before changing a file. A subagent that only searches skips them.

The brief also covers an auditor sent to another repository than the session's.
It says where the shared guidelines are, since common's copy of the auditor
names them by relative path, and that the audited repository's own guidelines
apply. It asks for any guideline that cannot be read to be reported, because an
audit done without the rules still returns findings that look right.

When Claude is about to open a pull request, mark it ready or merge it,
[hooks/remind-audit-pr.sh](../hooks/remind-audit-pr.sh) reminds the user if no
report under `.iglootools/audits/` covers the current commit: it takes the SHA
after `..` in each report's `Scope:` line, the head an `audit-pr` or
`audit-pr-stack` report audited. It does not block the command, since an audit
is a judgment call rather than a gate, and pull requests opened outside Claude
get no reminder. The reminder is a `systemMessage`, shown to the user and not
given to Claude, so it never prompts Claude to start an audit on its own.

When Claude is about to push a branch other than the default one,
[hooks/remind-clean-branch.sh](../hooks/remind-clean-branch.sh) asks it to read
the branch as its reviewer will and fold any rework first, as
[git.md](../guidelines/coding/git.md#rebase-and-clean-up-before-asking-for-review)
says. That pass is easiest to skip when adding commits to a pull request
already open, since nothing else marks the moment.

Once such a push is done,
[hooks/remind-pr-description.sh](../hooks/remind-pr-description.sh) asks
GitHub whether the branch has an open pull request, and if it does, asks Claude
to read its title and description again against the branch, as
[git.md](../guidelines/coding/git.md#keep-the-description-true-to-the-branch-after-every-push)
says. It runs after the push, so that the description is compared with what the
pull request now holds, and it stays quiet when `gh` is missing or cannot
answer.

Common wires every script but `remind-audit-pr.sh` in its own
`.claude/settings.json`, as it does not load its own plugin. That wiring is
generated from [hooks/hooks.json](../hooks/hooks.json) by
`iglootools common plugin project-hooks`, and
`iglootools repo checks lint project-hooks` fails when the two disagree. Which
of the plugin's scripts common wires is declared in
[src/iglootools/common/plugin/hooks.py](../src/iglootools/common/plugin/hooks.py),
which must name every script the plugin runs, so a new hook is wired or left out
by decision.

## Auditing consistency across the projects

The `audit-consistency-*` skills, run as
[usage.md](usage.md#check-the-projects-against-common) shows, compare one area
of common with the same area in every iglootools project checked out beside it,
and the projects with each other.

They are skills of this repository, under `.claude/`, not of the plugin: they
run from common's checkout, read its siblings, and their fixes start in common,
so they would mean nothing in a project that installs the plugin.

Each skill names its area's files, the notes its auditors need, and how the
work splits into passes: common against itself, each project against common,
and the projects against each other. Everything else is shared: the
[procedure](../.claude/audit-consistency/procedure.md) for finding the
checkouts, running and verifying the auditors and writing the report, and the
[`consistency-auditor` agent](../.claude/agents/consistency-auditor.md) with
the categories and the format it returns. Another area, such as the workflows,
is one more `audit-consistency-<area>` skill.

Their reports go to `.iglootools/audits/` beside the plugin's, with no `Scope:`
line, which the reminder hook above would read as an `audit-pr` of that commit.

## The hook that loads the indexes

[hooks/load-guideline-indexes.sh](../hooks/load-guideline-indexes.sh) runs on
`SessionStart`, and its stdout becomes context the agent sees. It prints a short
header saying how to use the indexes, then `guidelines/README.md` and every
directory's `README.md`, each under its absolute path so that the relative links
inside it resolve. A new directory under `guidelines/` is picked up without
touching the hook.

The hook fires on `startup`, `clear` and `compact`, and deliberately not on
`resume` or `fork`: a resumed or forked session still carries the earlier
injection in its transcript, while a compacted one may have had it summarized
away.

The project's guidelines entry file goes out last, when it exists
(`docs/guidelines.md`, or `docs/guidelines/README.md` when the guidelines are
split), under a heading that says it overrides the shared rules: an override the
agent only reads on demand is one it does not have in front of it while writing
the code it overrides. Every other `guidelines.md` and `guidelines/**/*.md` the
project tracks is listed after it by path, with what it governs, and read when a
change reaches that. If a file cannot be read, the hook says so in the injected
text rather than emitting nothing, because an index that failed to load must not
be indistinguishable from guidelines that do not apply.

## How common applies its own guidelines

Every other iglootools project gets the guidelines from the plugin, which it
enables in its committed `.claude/settings.json` (see
[installation.md](installation.md)). Common does not enable the plugin. Its
`.claude/settings.json` runs the plugin's hooks from the working tree instead,
generated from `hooks/hooks.json` by `iglootools common plugin project-hooks`:

| | Another project | Common |
|---|---|---|
| The indexes | the `SessionStart` hook injects them from the installed plugin | the same hook, run from the working tree |
| The guidelines a change reaches | the agent reads them from the installed plugin, as the indexes route it | the same, from the working tree |
| The other hooks | from the installed plugin | from the working tree, all but the reminder to run `/iglootools:audit-pr` |
| Audit skills and the auditor agent | from the installed plugin, as `/iglootools:audit-pr` | copies under `.claude/`, as `/audit-pr`, generated from the working tree by `iglootools common plugin project-skills` |

Settings files reach every client, so this needs no setup in the terminal, in
VS Code or anywhere else.

### How common came to load its own plugin this way

Common needs the plugin as the branch has it, in every session, from any
client. Each way of getting there was tried or weighed:

| Way | Follows the branch | Works in VS Code with no setup | Skills under their plugin names | Cost |
|---|---|---|---|---|
| Install the released plugin | no | yes | yes | the agent follows the released rules while editing the new ones (below) |
| `claude --plugin-dir .`, typed each time | yes | no | yes | forgotten in most sessions |
| `CLAUDE_CODE_PLUGIN_DIRS` from `mise.toml` ([ADR-008](architecture-decision-record.md#adr-008--load-the-plugin-from-the-working-tree-in-commons-own-sessions)) | yes | no: the extension starts Claude Code with the editor's environment, which mise has not set | yes | a wrapper, a terminal, or launching the editor from a shell |
| `env` in `.claude/settings.json` | — | — | — | does not load the plugin at all |
| The checkout as a directory marketplace | no: installing copies the plugin into Claude Code's cache | yes | yes | a reinstall after every change |
| Hooks wired and skills copied into `.claude/` ([ADR-011](architecture-decision-record.md#adr-011--wire-the-plugins-hooks-in-commons-project-settings-not-through-claude_code_plugin_dirs), [ADR-012](architecture-decision-record.md#adr-012--copy-the-plugins-skills-and-agents-into-commons-claude)) | yes | yes | no: `/audit-pr`, not `/iglootools:audit-pr` | two generators, and generated files committed beside their sources |

Common takes the last. What it gives up:

- **Two names for each skill.** Common's copies drop the `iglootools:`
  namespace, so a skill is `/audit-pr` here and `/iglootools:audit-pr`
  everywhere else, and a skill that names another is rewritten in its copy.
- **Generated files to keep in step.** A change to a hook, skill, agent or
  runbook needs `iglootools repo checks gen`, and shows twice in a diff.
  `lint-project-hooks` and `lint-project-skills` catch a copy left behind.
- **The plugin's packaging is not exercised.** Nothing in a normal session loads
  `.claude-plugin/` or resolves `${CLAUDE_PLUGIN_ROOT}`. To try the plugin as
  other projects get it, start a session with `claude --plugin-dir .`, as
  [setup-development-environment.md](setup-development-environment.md#loading-the-plugin-from-the-working-tree)
  shows, and the hooks then run twice.
- **One hook stays unwired.** `remind-audit-pr.sh` names `/iglootools:audit-pr`,
  which common's sessions do not have.

### Why common does not install its own plugin

An installed plugin is a released copy, cached outside the repository, and
`${CLAUDE_PLUGIN_ROOT}` points at that copy. In another project that is what you
want. In common, the copy is behind the files being edited, because a branch
here is the next release:

- **The agent would follow the old rule while editing the new one.** The hook
  would inject the released `general.md` while the branch changes it. With two
  versions of a rule in context, the agent cannot tell which one applies.
- **It would read and edit the wrong files.** The hook prints the absolute paths
  of the guidelines under the plugin root, so links followed from the injected
  text lead into the cache, not the checkout.
- **Audits would check a branch against the guidelines it replaces.**
- **Changes to the plugin could not be tested cleanly.** Loading the working
  tree with `--plugin-dir` next to an installed copy loads two plugins with the
  same name. At best the guidelines are injected twice. At worst you cannot tell
  which copy's hooks and skills ran.

Running the hooks from the project, and copies of the skills and agents, avoids
all four. A new plugin hook fails `iglootools common plugin project-hooks` until
`WIRED_IN_PROJECT` in `src/iglootools/common/plugin/hooks.py` says whether
common wires it.

### Why the skills are copied, and how

Project skills do not fill in `${CLAUDE_PLUGIN_ROOT}`, and have no `iglootools:`
namespace. So `iglootools common plugin project-skills` copies `skills/`,
`agents/` and the runbooks under `audit/` into `.claude/`, rewriting what only a
plugin resolves: a plugin path becomes a path from the repository root, a
runbook is read from its copy, and `/iglootools:audit-pr` becomes `/audit-pr`.
It refuses a copy that would still name `CLAUDE_PLUGIN_ROOT` or an `iglootools:`
name, and `lint-project-skills` fails on a copy that differs. Change the
plugin's file, never the copy: each copy says where it comes from. Why copies
rather than loading the plugin is
[ADR-012](architecture-decision-record.md#adr-012--copy-the-plugins-skills-and-agents-into-commons-claude).

## The `iglootools` command

The shared command lives in `src/iglootools/`, one package per domain. The
domains are in order, highest first, and each imports only from the lines below
its own:

| Package | What it is about |
|---|---|
| `cli` | the root app, and the scopes made of several domains' commands |
| `common`, `pins` | maintaining common itself; checking the projects' pins on it, and moving them to its releases |
| `standards`, `checkouts`, `project` | what a project is held to; keeping one checkout, or all of them, in line with GitHub, merged branches included; running, cleaning, building and recording a project |
| `pullrequests`, `commonpins` | landing changes, dependency updates included; which release of common a project pins, and which there are |
| `workspace` | where the workspace is, where each repository is checked out in it, and running a command in each |
| `repo` | one repository checked out on this computer: cloning and fetching it, and its origin |
| `projectfacts` | the project a command works on, as the other domains read it: its settings, tasks, lock files and own commands |
| `preflight` | what a command needs before it starts |
| `tools`, `services` | the programs on this computer (`git`, `claude`); the services on the network (`github`) |
| `foundation` | helpers and types that know no domain |

Two packages on one line do not import each other. Two more serve every line, so
they are on none: `cliwiring`, which every command shares, and `api`, for the
projects' own commands. A new package fails the contract until it is given its
line.

- **New code goes to the domain it changes with.** In `standards` is what
  changes when a guideline does; in `project`, what runs or builds a project,
  and in `projectfacts`, what several domains read of one. `standards` has one
  package per kind of standard, named after its command group: `checks`, which
  runs them all, `setup`, `commits`, `docs`, `python`, `shell`,
  `githubworkflows` and `githubsettings`.
- **A workspace holds repositories, and a repository holds projects**, so
  `workspace` may use `repo`, and `repo` may use `projectfacts`, never the
  reverse. Today each repository holds one project, at its root. `workspace` and
  `repo` know nothing of what is done in a checkout beyond finding, cloning or
  fetching it, and running in it the command a domain above gives. The rest is
  in the domain above that it is about: what `workspace project run` runs is in
  `project`, and `sync`, `status` and `prune-branches` are in `checkouts`. A
  repository's name and settings on GitHub are in `services.github`, its
  checkout in `repo`.
- **Another service goes beside `services.github`**, and another program beside
  `tools.git`. Only the code that knows no rule of ours is there: which GitHub
  settings we want is in `standards.githubsettings`.
- **`foundation` is only for what knows no domain.** What one domain owns is in
  that domain, even when several others use it.

A package prints only from its `cli`, a module or, with several commands, a
package of one module per command, and from the `cliwiring` modules. No package
imports another that imports it back, nor a module a sibling that imports it
back, outside the CLI. The packages are grouped by domain, so the layers of
[cli.md › Layers](../guidelines/coding/cli.md#layers) are modules within each,
not packages at the top:

- **Presentation** is each package's `cli`, the `output` module that
  words its results, the `cliwiring` modules below, and the top-level `cli`.
  Only presentation imports Rich, Typer or an `output` module.
- **A command is in the domain it is about, and its scope registers it.**
  `iglootools repo checkouts sync` is `checkouts/cli/repo/sync_cmd.py`, and
  `workspace checkouts sync` is `checkouts/cli/workspace/sync_cmd.py`, with what
  both take and print beside them, in `checkouts/cli/`. Each is a plain
  function: `cli/repo.py`, `cli/workspace.py` and `cli/python.py` give the
  commands their names, their order in `--help` and the rules they cite. A group
  whose commands are all one package's, such as `docs`, has its Typer app there,
  as all of `common`'s do: `cli/common.py` only puts them together.
- **A command is `iglootools <scope> <group> <command>`**, always in full, as
  [the shared rules on commands](../guidelines/coding/cli.md#commands) have it.
  The scope is `common`, `workspace` or `repo`; the group is
  [named after a domain](../guidelines/coding/cli.md#name-a-command-group-after-the-domain-that-holds-its-code).
  `doctor` alone has no scope: it checks this computer.
- **A command's name gives its module.** `<scope> <group> <command>` is in the
  package named after the group, in `cli/<scope>/<command>_cmd.py`, in
  `cli/<command>_cmd.py` when one scope has the group, or in `cli.py` when that
  holds the whole group. `tests/test_command_modules.py` fails on a command
  elsewhere, and lists the modules made for several commands, such as
  `family_cmds.py`.
- **`repo` and `workspace` commands never import each other**, and only the
  top-level `cli` imports a package's `cli`: a contract fails on either.
- **The top-level `cliwiring` holds what every command shares**, one module per
  thing: `console` prints, `invocation` says what the command runs on, `epilog`
  cites the guidelines in `--help`, and `grouping` adds a group to a scope.
- **A package's own `cliwiring` holds the CLI code that other packages' commands
  use**: `services.github.cliwiring` opens GitHub, `workspace.cliwiring` finds
  the repositories a command works on and runs a command in each,
  `repo.cliwiring` the one at `--root`, `preflight.cliwiring` checks a command's
  requirements, `project.cliwiring` runs the project's own commands,
  `checkouts.cliwiring` sets the workspace up, and `standards.docs.cliwiring`
  regenerates a document's part. What only a package's own commands share stays
  in its `cli`.
- **`api.py` is for the projects' own commands**
  ([iglootools-cli.md](../guidelines/project-setup/iglootools-cli.md#import-only-iglootoolsapi)):
  it gathers what they may import, and nothing here imports it.
- **An operation of several steps is a package, one module per step**, as
  `checkouts.sync` and `tools.claude.pluginsync` are: `model` holds the values,
  `facts` reads, `plan` decides, `carryout` changes, and one more module runs
  them.
- **Everything else is core**: it returns kinds and fields, reports progress as
  values, and never imports presentation.

The import-linter contracts in `pyproject.toml` and `tests/test_core_imports.py`
enforce these, run by `iglootools repo checks lint boundaries` and the tests.
Its tests are under `tests/`. How projects install, configure and pin it, and
how to try a change against one of them before releasing, is in
[guidelines/project-setup/iglootools-cli.md](../guidelines/project-setup/iglootools-cli.md).

### Why each command checks its own requirements

Every program and credential a command depends on (git, a GitHub token, mise,
`claude`) is declared once, with what it is for and how to get it, in
[src/iglootools/preflight/requirements.py](../src/iglootools/preflight/requirements.py),
which also groups them by the subsystem that needs them. A command calls
`ensure` in `preflight/cliwiring.py` with its subsystem's group before its
first change. Anything missing stops it with exit 1, how to fix each, and a
pointer to `iglootools doctor`, which checks every requirement at once and
says which commands need each one. No command runs `doctor` itself.

- **Before the first change**, because a tool found missing halfway leaves work
  half done: a release whose version bump has merged but whose tags could not
  be made, or an adopt merged with the project's plugin left on the old
  release for want of `claude`.
- **Only its own group**, because checking everything would stop a command for
  a tool it never uses: `repo project run` for want of a GitHub token, or
  `repo checkouts prune-branches` for want of `claude`.
- **A GitHub token** is found in `GH_TOKEN`, then `GITHUB_TOKEN`, then from
  `gh auth token`; only that last runs anything.

Sync's plugin step is the exception: it looks for `claude` only when it reaches
that step, and reports a missing one as a problem rather than stopping, so the
checkouts are still brought in line on a machine without Claude Code.

### Why the workflow rules read arbitre's facts

`iglootools repo github-workflows lint` checks the rules of
[workflows.md](../guidelines/project-setup/workflows.md#lint-every-workflow-with-arbitre-and-the-iglootools-rules)
that arbitre has no rule for, such as a workflow's name matching its file.
It reads the workflows through `arbitre --export-facts`, a versioned JSON
of each workflow's triggers, jobs, steps and inputs with their lines, rather
than parsing the YAML itself.

- **One parser.** The facts come from the parser that lints the same files, so
  a rule never sees a workflow differently from arbitre, and the package
  needs no YAML library.
- **The comments come from the text.** The facts leave comments out, and the
  script of a `run:` step, so the rules read those from the file's lines, at
  the lines the facts give.
- **The shared arbitre settings ship in the package** (`arbitre.yaml`
  beside `lint.py`), and the command passes arbitre a config that extends
  them and then the project's own `.github/arbitre.yaml`. arbitre reads
  the project's file only when no config is given, and a project still on an
  older `iglootools` keeps its own settings alone.

## Checking the pins on common

A project pins a release of common in several files.
`iglootools repo pins adopt` moves every pin to a release, looking in every
tracked file that mentions common rather than in a list of files, and
`iglootools repo pins lint`, run offline as each project's
`lint-common-pins` check, keeps them in agreement between adopts.

| | Every project |
|---|---|
| The `iglootools` command | a dev dependency in `pyproject.toml`, `iglootools @ git+https://github.com/iglootools/common@v<version>`, run as `uv run --no-sync iglootools …`; a project without Python has a `pyproject.toml` for this alone ([ADR-004](architecture-decision-record.md#adr-004--install-the-iglootools-command-through-uv-in-every-project-python-or-not)) |
| Where the tag's commit is recorded | `uv.lock`: `common?rev=v<version>#<commit>`, written when `uv lock` resolved the tag |
| Other pins | the reusable workflows (by SHA, with `# v<version>`), the `base` Renovate preset, and the `python` one in a Python project |
| What keeps the release current | adopt, as each release lands; Renovate after the 14-day hold, as the fallback, through the `base` preset's manager for the dependency and its own for the workflows and presets |
| What `adopt` does | moves the pins, then regenerates `uv.lock`, which records the new commit; once merged, updates the Claude Code plugin installed for the project |
| What `lint-common-pins` verifies | every pin names one release, adopt would move each, every SHA pin has its tag comment, and the release and every workflow SHA match `uv.lock`'s record |

Why the check runs offline, trusting `uv.lock`'s record, is in
[ADR-001](architecture-decision-record.md#adr-001--check-the-pins-on-common-offline-trusting-uvlock-and-iglootools_versions-name).

### Why adopting renames commands

A project calls `iglootools` commands by name, in its documents and its
`[tool.iglootools.commands]`, and runs the release it
pins. When a release renames a command, a project adopting it would fail its own
checks on the old name, and the adopt pull request would never merge. So adopt
rewrites each renamed command in the project's tracked files, from the table in
`iglootools.pins.renames`, in the commit that moves the pins. Old names are
dropped outright rather than kept as aliases, which would need removing later.
A rename stays in the table while a project
may still pin a release from before it. The table is empty now: every
project pins a release from after the last rename, of 8.0.0.

Renaming `pins adopt` itself takes one more step: `sync --adopt-common` runs the
command of the release it adopts, by the name its own release knows, so it fails
across the rename. Adopt that release from common's checkout instead, as
[releasing-and-publishing.md](releasing-and-publishing.md#releasing) does.

Tools are renamed the same way, from the table in
`iglootools.pins.toolrenames`: jactionlint became arbitre in 6.0.0, and each
project's pin and configuration file were changed by hand. The table holds a
version only where the old name's does not exist under the new one, since
Renovate moves the version afterwards. It moves the mise version the workflows
pin too, so adopting touches that one only below `MINIMUM_MISE`, which a
release raises when it needs a newer mise.

### What adopting changes, in order

Each step is planned on the text the one before leaves, so a file two of them
change is written once, with both:

1. the pins, the commands and tools the release renamed, and a mise version too
   old for it;
2. what `lint-setup --fix` corrects (`iglootools.standards.setup.fixing`), which
   adopting calls rather than repeats
   ([ADR-013](architecture-decision-record.md#adr-013--fix-in-every-adoption-what-has-one-right-result));
3. the workflows the release generates.

Then `mise.lock` is regenerated when the tools changed, and `uv.lock` always.
The project's `iglootools repo checks gen` and `repo checks fmt` come last, on
the release just locked, since a release can change what they write. They run
the project's own code, in the environment `workspace project run` gives a task
([why](#why-run-cleans-the-environment-it-starts-tasks-in)). One that fails does
not stop the adoption: the pull request says so, and its checks stay red. Only
files git tracks, or adopting wrote, are committed, so one a task leaves behind
cannot reach a pull request that merges on its own.

The commit message names the setup rules it corrected, so a reviewer can tell a
moved pin from a changed setting. The pull request's description lists the
findings left, each of which needs a decision, so whoever finishes it starts
from the list rather than from a failed check.

## Adopting a release everywhere

`iglootools workspace pins adopt` works on the projects checked out in the
workspace: the directory `IGLOOTOOLS_WORKSPACE` names, or else the nearest one,
from where it runs up, holding a `.iglootools-workspace` directory
([setup](setup-development-environment.md#the-iglootools-workspace)). It runs
from common's checkout or from the workspace's own `iglootools`, which sync
keeps on the newest release, so the release it adopts needs no install in the
projects. Nothing is guessed, not even common's parent directory: a run that
picked the wrong directory would adopt in the wrong checkouts, or report every
project missing. It takes every git checkout there whose `origin` is a
repository of the iglootools organization and that pins common, narrowed by
`--only` and `--exclude`, and passes over the rest with the reason. It then
lists every repository of the organization and reads the `renovate.json` on the
default branch of each one with no checkout in the workspace. One that extends a
preset from common, as every project that adopts common does, fails the run: a
project nobody cloned would otherwise be silently left on the old release. One
that does not, or has no `renovate.json`, is skipped with a warning, so a
project meant to pin common but missing the preset is seen; an archived one is
skipped unread, since it cannot take a pull request.

Before changing any project it checks that each one's `origin` is reachable
with git and ssh unable to prompt. One problem anywhere stops the run while
nothing has happened. A checkout's branch and changes are not checked: adopt
works in a temporary worktree started from GitHub's default branch, so a session
working in the checkout is never switched or blocked
([ADR-006](architecture-decision-record.md#adr-006--adopt-a-release-in-a-temporary-worktree-not-in-the-projects-checkout)).

Then each project runs `repo pins adopt` in a thread of its own. The work is
almost all waiting, on CI and on GitHub's API, so threads cost nothing and keep
the tested, synchronous adopt as it is. Each project's waits go through a sleep
that an interrupt cancels, so Ctrl-C stops every project at its next poll;
pushes take turns behind one lock, so two credential helpers never run at once;
and a failure in one project leaves the others running. adopt is safe to run
again, picking up from the pull request or branch an earlier run left, so
rerunning adopt after an interruption or a failure resumes each project
where it stopped. Progress is a live table in a terminal and lines prefixed with
the project's name elsewhere, from the same events.

Once every project has finished, each one on the release has its Claude Code
plugins brought up to date, as `iglootools workspace checkouts sync` does: each
marketplace the projects use is refreshed once, then every plugin a project's
`.claude/settings.json` enables is updated where it is installed for that
project and installed where it is not, with `--scope project`, one project
after the other, since Claude Code keeps a single list of installs for every
project. Which version a project loads is recorded only on the machine, so
without this step a merged adopt left every session on the old guidelines.
Whether a plugin is installed for a project, and at which version, is read from
`claude plugin list --json` rather than trusted from the commands, for two
reasons: `claude plugin update` reports success in a project that has no
install of its own, and the marketplace serves the newest release on common's
default branch, which is not the adopted one when a later release exists. The
first is why a missing install is installed rather than updated; the second is
a warning.

The workspace's own `iglootools` moves to the release last, as
`workspace checkouts sync` moves it to the newest: its `pyproject.toml` and
`mise.toml` are written from common at that release, then installed. A release
older than the newest moves it back, and the next sync forward again.

**No project depends on another**, so the projects run in any order and at once.
If one ever did, for instance a project consuming another's package,
adopt would need an order: adopt and release the dependency first, then
the projects that depend on it, which turns the single parallel step into
stages.

## The workspace commands

`iglootools workspace` works on every repository of the organization, listed
from GitHub with the archived ones left out, each looked for at
`<workspace>/<name>`. The listing is kept in
`.iglootools-workspace/cache/repositories.json` and reused while younger than
`--cache-ttl` (7 days) unless `--refresh`: repositories are rarely created or
archived, and every command starts from the list. Only the list is cached; what
changes by the hour, such as open pull requests and their checks, is always
asked again. A cache file that cannot be read is an error naming `--refresh`,
not a silent refetch. A checkout whose origin is another repository, or a
directory there that is not a checkout, is reported and left alone. Each command
runs the repositories at once and reports every one's problems, failing if any
had one. `iglootools repo` runs the same core on the repository checked out at
`--root` alone, with the same options and output.

### Give repo and workspace the same commands

Every `workspace` command has a `repo` form, and every `repo` command a
`workspace` one, under the same group and name. A command that makes sense at
one scope only, or that `workspace checks` or `workspace project run` already
runs everywhere, goes in `ONE_SCOPE_ONLY` in
[tests/test_command_scopes.py](../tests/test_command_scopes.py), with the
reason the other scope has no use for it. That test fails on a command in one
scope alone that the list leaves out, and on an entry that no longer names
such a command.

**Why:** what someone runs on one checkout is what they then want on all of
them, and the reverse. A command added to one scope alone leaves the other
without it until someone notices. The test makes adding a command to one scope
a choice, with its reason written down, not something nobody noticed.

- **Both forms share one core**, as `sync` shares `checkouts/sync/`. The
  `workspace` form runs it in each checkout at once, and the `repo` form runs it
  in `--root`. Their options and output match, so neither needs explaining
  apart.

### Why sync leaves some checkouts where they are

The checkouts are where people and agent sessions work, so sync changes only
what holds nobody's work. A clean checkout is switched to the default branch
from any branch, since every commit there is safe on its branch. A branch whose
pull request merged is then deleted, and any other branch is kept, with a
warning that sync left it. Sessions that should not be switched work in a
worktree of their own, which sync never switches. A checkout with uncommitted
changes is not switched, because the changes are nobody's commit yet.
`--force` stashes them first, with a message naming the branch and sync, and
the warning says how to get them back. The stash is a step of the plan, so a
dry run shows it. The default branch is
fast-forwarded wherever that is safe: by its ref when no checkout has it, by a
fast-forward merge when the one that has it is clean.

Branches go as `repo checkouts prune-branches` decides, through the same helper:
those whose latest pull request merged, on GitHub and locally, except one pushed
to after the merge, as Renovate does when it reuses a branch name, and a local
one `git branch -d` refuses because it holds commits the default branch lacks.

The worktrees Claude Code's agents leave under `.claude/worktrees/` go too,
first, since git deletes no branch a worktree has checked out, and so do their
local `worktree-<name>` branches, which never have a pull request to go by.
Claude Code removes such a worktree itself only when the agent changed nothing,
and an agent that committed leaves both behind. Each goes once origin's default
branch holds every commit in it, judged by ancestry, so work restaged onto
another branch is kept until a person deletes it. A locked worktree stays,
because Claude Code locks one while its agent runs, and so does one with
uncommitted changes, which `git worktree remove` refuses without `--force`
anyway.

### Why sync installs plugins, not only updates them

A project commits which Claude Code plugins it enables, but whether each is
installed, and at which version, is recorded only on the machine, and Claude
Code loads a plugin only once both hold. So sync adds each marketplace the
plugins need that the machine lacks, from where a project declares it under
`extraKnownMarketplaces`, refreshes the others, and installs each enabled plugin
at project scope where it is missing and updates it elsewhere. It reads what is
installed from `claude plugin list --json` rather than from the commands' exit
codes, since `claude plugin update` succeeds in a project with no install of its
own. It then asks again from inside each project, because Claude Code says
whether a plugin is enabled for the directory it is asked in: a plugin
installed but turned off there, as a personal `.claude/settings.local.json`
can, is reported. A session already open in the project loads the change after
a restart or `/reload-plugins`.

### Why the workspace is set up as a project

The workspace runs `iglootools` the way every project does, through uv from a
`pyproject.toml` and its `uv.lock`, rather than as a tool installed by `uvx` or
mise's `pipx:` backend, which would resolve the command's dependencies again on
each machine
([iglootools-cli.md](../guidelines/project-setup/iglootools-cli.md#install-it-as-a-dev-dependency-pinned-to-a-release)).
Sync reads everything from common's newest release, so the workspace follows
the releases with nothing to bump by hand. Its `mise.toml` is not a template:
it holds the entries of common's own `mise.toml` at the release that
`INHERITED`, in `iglootools.checkouts.toolchain`, names, with their values, so
a change to the guidelines reaches the workspace through common's file, which
follows them. A test fails when an entry on that list disappears from common's
`mise.toml`.

The list is the decision. mise reads every configuration from the current
directory up, so the workspace's `mise.toml` applies in every project as well,
and the list holds only what each project sets the same way: the tools, the uv
variables, sourcing the uv environment and `[deps.uv]`. mise sources and
installs the environment of the nearest uv project, so inside a project
`iglootools` is that project's own, and a `mise run` there installs nothing for
the workspace. A task or a project's own setting would show in every project,
so neither is on it. Each project's `mise.lock` still lists only its own
tools.

The workspace's `.claude/settings.json` follows the same idea. It enables the
iglootools plugin and `PROJECT_PLUGINS` exactly as a project declares them,
marketplace included, so a session opened in the workspace to work across the
projects has the guidelines. Sync's plugin step treats the workspace as one more
project, under the name `(workspace)`, which no repository can have, and
installs its plugins at project scope. The file is rewritten whenever it
differs, without reinstalling `iglootools`, since uv does not read it.

### Why run cleans the environment it starts tasks in

`iglootools` runs in common's environment: its virtual environment's `bin` is
first on `PATH`, `VIRTUAL_ENV` names it, and mise's record of the shell's
activation describes common's configuration. Started from there, a task in
another project found common's Python ahead of its own. `run` starts each task
without them, so mise builds the project's environment from its own
configuration.

## External Commands

Every program `iglootools` runs, with its arguments, `<…>` standing for a value.
What each one is for and how to install it is declared in
[requirements.py](../src/iglootools/preflight/requirements.py), and
`iglootools doctor` says which are missing:

| Program | Used for | Needed by |
|---|---|---|
| `git` | reading and changing checkouts, and pushing | nearly every command |
| `mise` | running a project's tools, tasks and locks | `checks`, `project`, `pins adopt`, `checkouts sync` |
| `uv` | a project's environment, build and lock, through mise | the same, and `repo python` |
| `claude` | installing plugins, and tagging a release of this one | `checkouts sync`, `pins adopt`, `common release cut` |
| `gh` | its token, when no variable holds one, and the demo's workflow runs | every command that calls GitHub, `repo demo upload` |
| `asciinema` | recording and uploading a demo | `repo demo` |
| `renovate`, `arbitre`, `shellcheck`, `dot` | looking up updates, linting, drawing the module graph | the command that does each |

GitHub itself is called over its API, not through `gh`.

### In a checkout

These change a checkout, its branches or what is on GitHub:

| Command | Purpose |
|---|---|
| `git clone -q <url> <name>` | clone a repository the workspace lacks |
| `git fetch -q [--prune] origin [<branch>]` | read what GitHub has, and forget the branches it deleted |
| `git stash push --include-untracked -m <message>` | set uncommitted changes aside, in `checkouts sync --force` |
| `git switch -q <branch>` | go to the default branch |
| `git switch -q --detach origin/<base>` | leave a merged branch when another worktree has the base |
| `git merge -q --ff-only <commit>` | fast-forward the default branch where it is checked out |
| `git update-ref refs/heads/<base> <new> <old>` | fast-forward it where no checkout has it |
| `git branch -q -d <branch>` | delete a merged branch, which git refuses if it holds other commits |
| `git branch -q -D <branch>` | delete a `worktree-<name>` branch of Claude Code's, [already found in the default branch](#why-sync-leaves-some-checkouts-where-they-are) |
| `git worktree prune`, `git worktree remove <path>` | remove a finished agent's worktree |
| `mise install`, `mise deps install` | install a checkout's tools and dependencies after a sync |
| `mise trust --quiet <workspace>/mise.toml` | trust the workspace's own configuration |
| `mise exec -- uv sync --python <version>` | install the workspace's `iglootools` |

### Shipping a branch

`repo pull-requests ship` runs these, and the merge itself goes through GitHub's
API:

| Command | Purpose |
|---|---|
| `git switch -q -c <branch>` | move commits made on the default branch to one of their own |
| `git branch -f <base> origin/<base>` | put the default branch back to GitHub's |
| `git rebase -q origin/<base>` | bring the branch up to date; `git rebase --abort` undoes one that conflicts |
| `git push -q -u --force-with-lease=refs/heads/<branch>:<seen> origin <branch>` | push it, unless GitHub has a commit this clone has not seen |

### Adopting or releasing

Both work in a temporary worktree, so the checkout's files stay as they are
until the merge, when the default branch is fast-forwarded as
[above](#in-a-checkout):

| Command | Purpose |
|---|---|
| `git worktree add -q --detach <path> origin/<base>` | make the worktree |
| `git switch -q -c <branch>`, or `-C <branch> origin/<branch>` | start the branch, or take up the one an earlier run pushed |
| `git add -- <paths>`, `git commit -q -m <message>` | commit what changed |
| `git push -q -u origin <branch>` | push it |
| `git worktree remove --force <path>` | remove the worktree, changes included |
| `mise exec -- uvx --from "iglootools @ git+https://github.com/iglootools/common@v<version>" iglootools --root <root> <scope> pins adopt <version> --skip-plugin` | adopt with the release's own `iglootools` |
| `mise lock` | regenerate `mise.lock` |
| `mise exec -- uv lock --upgrade-package iglootools` | move `iglootools` in `uv.lock` |
| `mise exec -- uv run --no-sync iglootools repo checks <family>` | write again what the release generates differently |
| `claude plugin validate .` | check the plugin before tagging it |
| `claude plugin tag --push -m "Release %s"` | make and push the plugin's tag |
| `git tag -a v<version> -m "Release <version>" <plugin tag>^{}` | tag the same commit for the workflows and the command |
| `git push -q origin v<version>` | push that tag |

The mise commands run under `env MISE_TRUSTED_CONFIG_PATHS=<worktree>`, which
trusts the worktree for that command alone, and `mise lock` without
`MISE_PYTHON_VERSION`, which it would lock in place of the pinned Python.

### Claude Code's plugins

| Command | Purpose |
|---|---|
| `claude plugin list --json`, `claude plugin marketplace list --json` | read what is installed |
| `claude plugin marketplace add <source>`, or `update <name>` | add a marketplace, or refresh it |
| `claude plugin install <plugin> --scope project`, or `update` | install a plugin, or update it |

### In a project

| Command | Purpose |
|---|---|
| `mise run <task> <arguments>` | run a project's task |
| `mise deps install uv --force` | recreate `.venv`, which `repo python reinstall` deletes first |
| `uv build --sdist --wheel` | build into `dist/`, emptied first, with `--require-hashes --build-constraints build-constraints.txt` where that file exists |
| `mise lock`, `uv lock`, `pnpm install --lockfile-only` | regenerate a lock, in `repo checks lock` |
| `uv pip compile - --universal --generate-hashes --no-header --no-annotate --quiet --output-file build-constraints.txt` | regenerate the build's lock |
| `git checkout -q --detach refs/tags/<tag>` | check out the release a workflow publishes |
| `mise exec -- uv run --no-sync iglootools repo <command>` | run a check or a cleanup with the iglootools each project locks, in the `workspace` commands |
| `renovate --platform=local --dry-run=lookup --report-type=file --report-path=<file>` | look up updates, changing nothing; in the `workspace` form, after `mise exec --no-deps --` |
| `arbitre --shellcheck=<path> --pyflakes= --config-file=<file> <workflows>` | lint the workflows |
| `arbitre --export-facts --no-online <workflows>` | read what the [workflow rules](#why-the-workflow-rules-read-arbitres-facts) judge |
| `shellcheck --external-sources <scripts>` | lint the shell scripts |
| `python -m pydeps <package> --show-dot --no-output …` | read the imports the module graph shows |
| `python -m typer <module> utils docs --name <command>` | write the CLI reference |

The other tools the checks run, such as ruff, ty and pytest, depend on the
project: `iglootools repo checks preflight --dry-run` prints each command.

### The demo

| Command | Purpose |
|---|---|
| `asciinema rec --return --overwrite --title <title> --window-size <size> --command <script> <file>` | record it |
| `gh run list --workflow <file> --status success --limit 1 --json <fields>`, `gh run view <id> --json <fields>` | find the run that recorded it |
| `gh run download <id> --name <artifact> --dir <directory>` | download its recording |
| `asciinema upload <file>` | publish the recording on asciinema.org |
| `git commit --message <message> -- <README>` | commit the README's new link |

### Reading only

The commands read a checkout with git commands that change nothing:
`status`, `log`, `diff`, `ls-files`, `ls-remote`, `show`, `show-ref`,
`for-each-ref`, `rev-parse`, `rev-list`, `merge-base`, `describe`,
`tag --merged`, `branch --show-current`, `remote get-url origin` and
`worktree list`. Others read `mise ls`, `mise which`, `mise tasks` and
`gh auth token`.
