# Development Workflow

How a task moves from the request to `main`: which of the three workflows it
follows, where its work happens, when its checks run, how its branches are
cleaned up, and how a change to iglootools/common reaches every project. Read
it at the start of every task, before committing or asking for review, after
cutting a release of common, and when moving something several projects share
into common. How commits and pull requests are shaped and written is in
[git.md](git.md). What `preflight` and `preflight-quick` run is in
[mise.md](../project-setup/mise.md#name-tasks-by-family).

<!-- toc -->
**On this page**

- [Choosing the Workflow](#choosing-the-workflow)
  - [Agree on the workflow before the first change](#agree-on-the-workflow-before-the-first-change)
  - [Interactive: iterate in small steps, and publish only when asked](#interactive-iterate-in-small-steps-and-publish-only-when-asked)
  - [PR-driven: the person reviews each pull request before it merges](#pr-driven-the-person-reviews-each-pull-request-before-it-merges)
  - [Autonomous: merge when green, and report afterwards](#autonomous-merge-when-green-and-report-afterwards)
- [Doing the Work](#doing-the-work)
  - [Work in a worktree of your own, away from the main checkout](#work-in-a-worktree-of-your-own-away-from-the-main-checkout)
  - [Watch the checks after each push, and fix what fails](#watch-the-checks-after-each-push-and-fix-what-fails)
  - [Clean up the branches and worktrees once the work has landed](#clean-up-the-branches-and-worktrees-once-the-work-has-landed)
- [Checking the Work](#checking-the-work)
  - [Check each commit with `mise run preflight-quick`](#check-each-commit-with-mise-run-preflight-quick)
  - [Run `mise run preflight` before review, and after a change it might break](#run-mise-run-preflight-before-review-and-after-a-change-it-might-break)
- [Sharing through Common](#sharing-through-common)
  - [Adopt each release of common in every project as soon as it is cut](#adopt-each-release-of-common-in-every-project-as-soon-as-it-is-cut)
  - [Add to common before removing the projects' copies](#add-to-common-before-removing-the-projects-copies)
<!-- tocstop -->

## Choosing the Workflow

### Agree on the workflow before the first change

Every task follows one of three workflows. Each one sets where the work
happens, when it is committed, when a pull request opens, and who merges it.

| Workflow | For | Where the work happens | Pull request | Merged by |
|---|---|---|---|---|
| [Interactive](#interactive-iterate-in-small-steps-and-publish-only-when-asked) | discovery, design, many judgment calls | the main checkout | at the end, once the person approves it | the person |
| [PR-driven](#pr-driven-the-person-reviews-each-pull-request-before-it-merges) | clear, lower-risk changes, such as fixing audit findings | a worktree per pull request | as soon as each is ready; one per project, or a stack | the person, or the agent once the person approves |
| [Autonomous](#autonomous-merge-when-green-and-report-afterwards) | mechanical changes, such as carrying a change across the projects | a worktree per pull request | as soon as the change is ready | the agent, once the checks pass |

The person names the workflow when they hand over the task. An agent that was
not told proposes one, says why, and waits for agreement before its first
change. The person can switch workflows at any point, and the agent says which
one it now follows.

**Why:** how much review a change needs varies more than its size suggests.
Naming the workflow up front settles what may be published without asking,
instead of leaving it to be guessed change by change.

**Not checked:** it is a step of the conversation with the person, which no file
records.

- **In every workflow, [git.md](git.md) still applies**: the history that
  reaches review is clean, and nothing bypasses a check, a ruleset or a
  permission prompt.
- **A task that changes kind changes workflow**: a mechanical change that
  meets a judgment call stops and asks, and may continue as PR-driven or
  interactive.
- When each workflow applies is refined as they are used.

### Interactive: iterate in small steps, and publish only when asked

Work in the main checkout of each repository involved, in small steps, with a
lot of feedback and a lot of rework. Leave a change uncommitted, or make one or
several commits, depending on how settled it is. Rework stays uncommitted until
the person has reviewed it, then folds into the commit it belongs in. Push and
open the pull request only at the end, once the person explicitly approves.

**Why:** most of the work is reworked before it is right, and every commit or
pull request made too early is one more thing to rewrite. In the main checkout,
the person reads, runs and edits each change as it is made, in the editor and
terminal they already have open.

**Not checked:** it is a step of the work with the person, which no file
records.

### PR-driven: the person reviews each pull request before it merges

Work in worktrees of your own. Shape the commits, open the pull requests the
change needs, and watch their checks until they pass. Then hand them to the
person, who reviews each one and merges it, or approves the merge.

**Why:** the change is clear enough to finish without discussion, but it still
deserves a person reading it before it lands. A pull request whose checks fail
is not ready for that reading.

**Not checked:** it is a step of the review on GitHub, which no file records.

- **A change can take several pull requests**: one per project it reaches, or
  a stack per project when its steps are easier to review apart, as
  [git.md › Give a pull request one intent](git.md#give-a-pull-request-one-intent-and-a-commit-one-step)
  describes.
- **List them when handing over**, with links, in the order to review them, and
  say which ones depend on which.

### Autonomous: merge when green, and report afterwards

Work in a worktree of your own, open each pull request, and merge it once its
checks pass with `iglootools repo merge-when-green <pr>`, then carry on. Stop
and ask when a check fails for a reason that is not mechanical, or when a
judgment call appears. At the end, list what was merged in each project, with
links, so the person can review it after the merge.

**Why:** reviewing a mechanical change before it merges costs the person's time
and catches little that the checks do not. The list keeps that review possible
after the merge.

**Not checked:** it is a step of the work, which no file records;
`merge-when-green` only refuses a pull request whose check failed.

- **`merge-when-green` refuses a pull request whose check failed.** Fix the
  failure as
  [Watch the checks](#watch-the-checks-after-each-push-and-fix-what-fails)
  describes, then run it again.

## Doing the Work

### Work in a worktree of your own, away from the main checkout

PR-driven and autonomous work happens in a separate worktree of each
repository involved, never in the main checkout. Start it from `origin/main`,
or from the branch a stacked pull request builds on:

```bash
git fetch
git worktree add -b <branch> <path> origin/main
```

**Why:** the main checkout is where interactive work happens. A branch switched
or a file changed under it disrupts that work, and its uncommitted changes would
leak into a pull request they do not belong to.

**Not checked:** it concerns the checkouts on a person's machine, outside the
repository.

- **One worktree per pull request.** A command that acts on the checkout, such
  as `merge-when-green` deleting the merged branch, then cannot touch another
  pull request's work.
- **Install the toolchain in each new worktree** (`mise install`, then any
  `mise run`), since `.venv` is not shared between worktrees.

### Watch the checks after each push, and fix what fails

After pushing a branch that has a pull request, follow its checks until they
finish: `gh pr checks <pr> --watch`, or `merge-when-green` in autonomous work.
When one fails, read its log (`gh run view <run> --log-failed`), fix the cause,
and push again. A failure the branch caused is folded into the commit that
caused it, as
[git.md › Fold rework into the commit it corrects](git.md#fold-rework-into-the-commit-it-corrects)
describes.

**Why:** a pull request is ready only when its checks pass. A failure left for
the person to find costs them a round trip, and in autonomous work it stops
everything queued behind it.

**Not checked:** it is a step after each push, which no file records.

- **A failure the branch did not cause**, such as a flaky test or an outage,
  is rerun once (`gh run rerun <run> --failed`). When it fails again, it is
  reported to the person, not worked around.
- **Never weaken a check to make it pass**: no skipped test, no new ignore,
  and no relaxed setting, unless the person agrees and the exception is written
  down as
  [applying-the-guidelines.md](../applying-the-guidelines.md#documented-exceptions)
  describes.

### Clean up the branches and worktrees once the work has landed

Once a pull request is merged, delete its branch, locally and on the remote,
and remove its worktree (`git worktree remove <path>`). Do the same for work
that was dropped. `iglootools repo prune-branches` deletes every merged branch
left over, and `workspace prune-branches` does so in every checkout.

**Why:** a merged branch left behind looks like work in progress, and a stale
worktree keeps its branch from being deleted.

**Not checked:** it concerns branches and worktrees outside the tree;
`iglootools repo prune-branches` cleans up, but nothing fails when one is left.

- **The session that starts an agent in a worktree of its own removes that
  worktree, and deletes the agent's branches**, once the agent's work has landed
  elsewhere or been dropped: cherry-picked or restaged onto another branch,
  merged under another name, or abandoned. Claude Code removes an agent's
  worktree only when the agent changed nothing, and
  `iglootools repo prune-branches` only one whose commits all reached the
  default branch unchanged. Restaged work would otherwise stay behind forever,
  looking unmerged.

## Checking the Work

### Check each commit with `mise run preflight-quick`

Run `mise run preflight-quick` before each commit. After rewriting a branch,
check that every commit on it still passes:

```bash
git rebase --exec 'mise run preflight-quick' <base>
```

**Why:** it runs every lint and the fast tests, quickly enough to run every
time, so a problem is caught in the commit that made it, while it is still
fresh and cheap to fold. A commit that fails its checks also stops
`git bisect` somewhere meaningless, as
[git.md › Keep refactoring apart from behaviour changes](git.md#keep-refactoring-apart-from-behaviour-changes)
explains.

**Not checked:** it is a step before each commit, which no file records.

- **In a linked worktree, `git rebase --exec` runs with `GIT_DIR` set**, so a
  suite that runs git must clear it first
  ([testing.md](testing.md#patch-only-in-the-three-documented-cases-and-list-each-one)),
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

**Not checked:** it is a step before review, which no file records; CI runs the
same checks after the push.

- **A change made in several projects at once is checked in all of them with one
  command**, from anywhere in the workspace:
  `uv run --no-sync iglootools workspace preflight` (or
  `workspace preflight-quick`). It runs the task in each project's own
  environment, writes each one's output to a log, and shows the end of a failing
  one.

## Sharing through Common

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

**Not checked:** it is a step of the release, across the other repositories,
which no file in this one records.

- **The adoption merges each pull request once its checks pass**, as the
  [autonomous workflow](#autonomous-merge-when-green-and-report-afterwards)
  does for mechanical changes. A project whose checks fail is fixed, then the
  same command rerun: it picks up each project where it stopped.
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

**Not checked:** it is an order of steps across several repositories, which no
file records.

- This is how a `PROMOTE` finding of the
  [consistency audit](../../docs/usage.md#check-the-projects-against-common)
  lands.
- **A bug in an `iglootools` command is fixed in common the same way**, rather
  than worked around in the project, and tried from a local checkout before
  the release
  ([iglootools-cli.md](../project-setup/iglootools-cli.md#try-a-change-from-a-local-checkout-before-releasing-it)).
