# Development Workflow

When to run a project's checks while working on it, and how a change to
iglootools/common reaches every project. Read it before committing, before
asking for review, after cutting a release of common, or when moving something
several projects share into common. What `preflight` and `preflight-quick` run
is in [mise.md](../project-setup/mise.md#name-tasks-by-family); how commits are
shaped is in [git.md](git.md).

<!-- toc -->
**On this page**

- [Checking the work](#checking-the-work)
  - [Check each commit with `mise run preflight-quick`](#check-each-commit-with-mise-run-preflight-quick)
  - [Run `mise run preflight` before review, and after a change it might break](#run-mise-run-preflight-before-review-and-after-a-change-it-might-break)
- [Sharing through common](#sharing-through-common)
  - [Adopt each release of common in every project as soon as it is cut](#adopt-each-release-of-common-in-every-project-as-soon-as-it-is-cut)
  - [Add to common before removing the projects' copies](#add-to-common-before-removing-the-projects-copies)
<!-- tocstop -->

## Checking the work

### Check each commit with `mise run preflight-quick`

Run `mise run preflight-quick` before each commit, and after rewriting a
branch, confirm that every commit on it still passes:

```bash
git rebase --exec 'mise run preflight-quick' <base>
```

**Why:** it runs every lint and the fast tests, quickly enough to run every
time, so a problem is caught in the commit that made it, while it is still
fresh and cheap to fold. A commit that fails its checks also stops
`git bisect` somewhere meaningless, as
[git.md › Keep refactoring apart from behaviour changes](git.md#keep-refactoring-apart-from-behaviour-changes)
explains.

- **In a linked worktree, `git rebase --exec` runs with `GIT_DIR` set**, so a
  suite that runs git must clear it first
  ([general.md](general.md#patch-only-in-the-three-documented-cases-and-list-each-one)),
  or its fixtures write into the repository being rebased.

### Run `mise run preflight` before review, and after a change it might break

Run the full `mise run preflight` before opening a pull request or marking one
ready, once the commits are squashed and in their final order. Run it earlier
only after a change whose breakage `preflight-quick` would miss and that would
be costly to find at the end: a change to what the slow suites exercise
(Docker, the filesystem, the network), to a shared interface many callers
depend on, or to the build or the dependencies. Fold what it catches into the
commits that caused it, as
[git.md › Fold rework into the commit it corrects](git.md#fold-rework-into-the-commit-it-corrects)
describes, then check every commit again with the `rebase --exec` above.

**Why:** `preflight` is what CI runs, including the suites `preflight-quick`
leaves out (Docker, a real filesystem, the network). A failure it would have
caught locally otherwise costs a CI round trip, and interrupts the review it
was meant to precede. Running it after every few commits buys little: most
commits are mechanical or caught by `preflight-quick`, and squashing and
reordering change what it checked anyway, so one run at the end covers them.
An earlier run pays only when a break would otherwise be built on: found at the
end, it means reworking every commit made on top of it.

- **A change made in several projects at once is checked in all of them with one
  command**, from anywhere in the workspace:
  `uv run --no-sync iglootools workspace preflight` (or
  `workspace preflight-quick`). It runs the task in each project's own
  environment, writes each one's output to a log, and shows the end of a failing
  one.

## Sharing through common

### Adopt each release of common in every project as soon as it is cut

Right after cutting a release of common, move every project to it from
common's checkout, with a dry run first:

```bash
uv run --no-sync iglootools workspace adopt-common <version> -n
uv run --no-sync iglootools workspace adopt-common <version>
```

**Why:** a release often changes several things that must move together, such
as a renamed task and the workflow calling it, so a project left behind runs
different checks and follows different rules from the others. Renovate holds
iglootools' releases for 14 days
([dependency-automation.md](../project-setup/dependency-automation.md#extend-the-shared-renovate-presets)),
so it is only the fallback for a project the adoption missed.

- **The adoption merges each pull request once its checks pass**, as
  [git.md › Autonomous](git.md#autonomous-merge-when-green-and-report-afterwards)
  describes for mechanical changes. A project whose checks fail is fixed, then
  the same command rerun: it picks up each project where it stopped.
- **`iglootools repo adopt-common <version>`** adopts the release in one
  project, from its checkout.
- The whole release, from cutting it to adopting it, is in common's
  [releasing-and-publishing.md](../../docs/releasing-and-publishing.md#releasing).

### Add to common before removing the projects' copies

When something several projects share moves into common (a rule, a task, a
workflow, a Renovate setting), add it to common, release it, adopt the release
everywhere, and only then remove each project's copy.

**Why:** every project has it at every moment. Removed first, a project goes
without it until the adoption reaches it, and nothing fails to say so.

- This is how a `PROMOTE` finding of the
  [consistency audit](../../docs/usage.md#check-the-projects-against-common)
  lands.
- **A bug in an `iglootools` command is fixed in common the same way**, rather
  than worked around in the project, and tried from a local checkout before
  the release
  ([iglootools-cli.md](../project-setup/iglootools-cli.md#try-a-change-from-a-local-checkout-before-releasing-it)).
