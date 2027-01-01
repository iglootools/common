# Development Workflow

How a task moves from the request to `main`, and how a change to
iglootools/common reaches every project. Read it at the start of every task,
before committing or asking for review, after cutting a release of common, and
when moving something several projects share into common. How commits and pull
requests are shaped and written is in [git.md](git.md). What `preflight` and
`preflight --quick` run is in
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
  - [Check each commit with `iglootools repo checks preflight --quick`](#check-each-commit-with-iglootools-repo-checks-preflight---quick)
  - [Run `iglootools repo checks preflight` before review, and after a change it might break](#run-iglootools-repo-checks-preflight-before-review-and-after-a-change-it-might-break)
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

**Why:** naming the workflow up front settles what may be published without
asking, instead of leaving it to be guessed change by change.

**Not checked:** process.

- **In every workflow, [git.md](git.md) still applies**: the history that
  reaches review is clean, and nothing bypasses a check, a ruleset or a
  permission prompt.
- **A task that changes kind changes workflow**: a mechanical change that
  meets a judgment call stops and asks, and may continue as PR-driven or
  interactive.

### Interactive: iterate in small steps, and publish only when asked

Work in the main checkout of each repository involved, in small steps, with
frequent feedback. Commit a change once it is settled. Rework stays uncommitted
until the person has reviewed it, then folds into the commit it belongs in. Push
and open the pull request only at the end, once the person explicitly approves.

**Why:** most of the work is reworked before it is right, and a commit or pull
request made too early is one more thing to rewrite. In the main checkout, the
person can read, run and edit each change as it is made.

**Not checked:** process.

### PR-driven: the person reviews each pull request before it merges

Work in worktrees of your own. Shape the commits, open the pull requests the
change needs, and watch their checks until they pass. Then hand them to the
person, who reviews each one and merges it, or approves the merge.

**Why:** the change is clear enough to finish without discussion, but a person
should still read it before it lands.

**Not checked:** process.

- **A change can take several pull requests**: one per project it reaches, or
  a stack per project when its steps are easier to review apart, as
  [git.md › Give a pull request one intent](git.md#give-a-pull-request-one-intent-and-a-commit-one-step)
  describes.
- **List them when handing over**, with links, in the order to review them, and
  say which ones depend on which.

### Autonomous: merge when green, and report afterwards

Work in a worktree of your own, open each pull request, and merge it once its
checks pass with `iglootools repo pull-requests merge-when-green <pr>`, then
carry on. Stop and ask when a check fails for a reason that is not mechanical,
or when a judgment call appears. At the end, list what was merged in each
project, with links, so the person can review it after the merge.

**Why:** reviewing a mechanical change before it merges costs the person's time
and catches little that the checks do not. The list keeps that review possible
after the merge.

**Not checked:** process.

- **`iglootools repo pull-requests ship` does it all for a commit that needs no
  more thought**, such as a version bump: it names the branch after the commit,
  rebases, opens the pull request and merges it once green. The commit's message
  becomes the pull request's title and description, so write it for the
  reviewer.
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

**Why:** switching a branch or changing a file in the main checkout disrupts the
interactive work happening there, and its uncommitted changes would leak into a
pull request they do not belong to.

**Not checked:** outside the repository.

- **One worktree per pull request.** A command that acts on the checkout, such
  as `merge-when-green` deleting the merged branch, then cannot touch another
  pull request's work.
- **Install the toolchain in each new worktree** (`mise install`, then
  `mise deps install`), since `.venv` is not shared between worktrees.

### Watch the checks after each push, and fix what fails

After pushing a branch that has a pull request, follow its checks until they
finish: `iglootools repo pull-requests watch-ci <pr>`, or `merge-when-green` in
autonomous work. When one fails, read its log with the command `watch-ci`
prints, fix the cause, and push again. A failure the branch caused is folded
into the commit that caused it, as
[git.md › Fold rework into the commit it corrects](git.md#fold-rework-into-the-commit-it-corrects)
describes.

**Why:** a failure left for the person to find costs them a round trip, and in
autonomous work it stops everything queued behind it.

**Not checked:** process.

- **Not `gh pr checks <pr> --watch`**: right after a push it can find no checks
  and stop, or judge the commit that a force-push replaced.
- **A failure the branch did not cause**, such as a flaky test or an outage,
  is rerun once (`gh run rerun <run> --failed`). When it fails again, it is
  reported to the person, not worked around.
- **Never weaken a check to make it pass**: no skipped test, no new ignore,
  and no relaxed setting, unless the person agrees and the exception is written
  down as
  [applying-the-guidelines.md](../applying-the-guidelines.md#documented-exceptions)
  describes.

### Clean up the branches and worktrees once the work has landed

Once a pull request is merged, delete its branch, locally and on the remote, and
remove its worktree (`git worktree remove <path>`). Do the same for work that
was dropped. `iglootools repo checkouts prune-branches` deletes every merged
branch left over, and `workspace checkouts prune-branches` does so in every
checkout.

**Why:** a merged branch left behind looks like work in progress, and a stale
worktree keeps its branch from being deleted.

**Not checked:** outside the repository.

- **The session that starts an agent in a worktree of its own removes that
  worktree, and deletes the agent's branches**, once the agent's work has landed
  elsewhere or been dropped: cherry-picked or restaged onto another branch,
  merged under another name, or abandoned. Claude Code removes an agent's
  worktree only when the agent changed nothing, and
  `iglootools repo checkouts prune-branches` only one whose commits all reached
  the default branch unchanged. Restaged work would otherwise stay behind
  forever, looking unmerged.

## Checking the Work

### Check each commit with `iglootools repo checks preflight --quick`

Run `iglootools repo checks preflight --quick` before each commit. After
rewriting a branch, check that every commit on it still passes:

```bash
git rebase --exec 'uv run --no-sync iglootools repo checks preflight --quick' <base>
```

**Why:** it runs every lint and the fast tests, so a problem is caught in the
commit that made it, while it is cheap to fold. A commit that fails its checks
also stops `git bisect` somewhere meaningless, as
[git.md › Keep refactoring apart from behaviour changes](git.md#keep-refactoring-apart-from-behaviour-changes)
explains.

**Not checked:** process.

- **In a linked worktree, `git rebase --exec` runs with `GIT_DIR` set**, so a
  suite that runs git must clear it first
  ([testing.md](testing.md#patch-only-in-the-three-documented-cases-and-list-each-one)),
  or its fixtures write into the repository being rebased.

### Run `iglootools repo checks preflight` before review, and after a change it might break

Run the full `iglootools repo checks preflight` before opening a pull request or
marking one ready, once the commits are squashed and in their final order. Run
it earlier only after a change whose breakage `preflight --quick` would miss and
that would be costly to find at the end: a change to what the slow suites
exercise (Docker, the filesystem, the network), to a shared interface many
callers depend on, or to the build or the dependencies. Fold what it catches
into the commits that caused it, as
[git.md › Fold rework into the commit it corrects](git.md#fold-rework-into-the-commit-it-corrects)
describes, then check every commit again with the `rebase --exec` above.

**Why:** `preflight` is what CI runs, including the suites `preflight --quick`
leaves out, so a failure caught locally saves a CI round trip. Running it more
often buys little, since squashing and reordering change what it checked. An
earlier run pays only when every commit made on top of a break would have to be
reworked.

**Not checked:** process.

- **A change made in several projects at once is checked in all of them with one
  command**, from anywhere in the workspace:
  `uv run --no-sync iglootools workspace checks preflight` (or
  `workspace checks preflight --quick`).

## Sharing through Common

### Adopt each release of common in every project as soon as it is cut

Right after cutting a release of common, move every project to it from
common's checkout, with a dry run first:

```bash
uv run --no-sync iglootools workspace pins adopt <version> -n
uv run --no-sync iglootools workspace pins adopt <version>
```

**Why:** a release often changes several things that must move together, such
as a renamed command and the workflow calling it, so a project left behind runs
different checks and follows different rules from the others. Renovate holds
iglootools' releases for 14 days
([dependency-automation.md](../project-setup/dependency-automation.md#extend-the-shared-renovate-presets)),
so it is only the fallback for a project the adoption missed.

**Not checked:** process.

- **The adoption merges each pull request once its checks pass**, as the
  [autonomous workflow](#autonomous-merge-when-green-and-report-afterwards)
  does for mechanical changes. A project whose checks fail is fixed, then the
  same command rerun: it picks up each project where it stopped.
- **The adoption makes every change with one right result**: the settings
  `iglootools repo setup lint --fix` corrects, the commands and tools the
  release renamed, and what `iglootools repo checks gen` and `repo checks fmt`
  write. What is left needs a decision, and is listed in the pull request's
  description.
- **`iglootools repo pins adopt <version>`** adopts the release in one
  project, from its checkout.
- The whole release, from cutting it to adopting it, is in common's
  [releasing-and-publishing.md](../../docs/releasing-and-publishing.md#releasing).

### Add to common before removing the projects' copies

When something several projects share moves into common (a rule, a task, a
workflow, a Renovate setting), add it to common, release it, adopt the release
everywhere, and only then remove each project's copy.

**Why:** removed first, a project goes without it until the adoption reaches it,
and nothing fails to say so.

**Not checked:** process.

- This is how a `promote` finding of the
  [consistency audit](../../docs/usage.md#check-the-projects-against-common)
  lands.
- **A bug in an `iglootools` command is fixed in common the same way**, rather
  than worked around in the project, and tried from a local checkout before
  the release
  ([iglootools-cli.md](../project-setup/iglootools-cli.md#try-a-change-from-a-local-checkout-before-releasing-it)).
