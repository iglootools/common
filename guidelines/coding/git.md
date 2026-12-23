# Git Guidelines

How commits and pull requests are shaped for review. Read it before committing,
rewriting a branch or opening a pull request. Every commit on a branch lands on
`main` as it is, so a branch reads as the clearest sequence of steps to the
final change, not as a record of how the author got there. Which workflow a
task follows, and so where its work happens and when it is pushed, merged and
cleaned up, is in [workflow.md](workflow.md).

<!-- toc -->
**On this page**

- [Give a pull request one intent, and a commit one step](#give-a-pull-request-one-intent-and-a-commit-one-step)
- [Keep refactoring apart from behaviour changes](#keep-refactoring-apart-from-behaviour-changes)
- [Commit the script behind a scripted change, then remove it](#commit-the-script-behind-a-scripted-change-then-remove-it)
- [Fold rework into the commit it corrects](#fold-rework-into-the-commit-it-corrects)
- [Merge with a merge commit, not a squash merge or a rebase merge](#merge-with-a-merge-commit-not-a-squash-merge-or-a-rebase-merge)
- [Write the subject as a Conventional Commit, and the body as the why](#write-the-subject-as-a-conventional-commit-and-the-body-as-the-why)
- [Write the message plainly, for someone reading the log](#write-the-message-plainly-for-someone-reading-the-log)
- [Write the pull request's title and description for its reviewer](#write-the-pull-requests-title-and-description-for-its-reviewer)
- [Keep the description true to the branch after every push](#keep-the-description-true-to-the-branch-after-every-push)
- [Type a change users read as `feat:` or `fix:`, never `docs:`](#type-a-change-users-read-as-feat-or-fix-never-docs)
- [Mark no commit as breaking before 1.0.0](#mark-no-commit-as-breaking-before-100)
- [Check the messages with `lint-commits`](#check-the-messages-with-lint-commits)
- [Rebase and clean up before asking for review](#rebase-and-clean-up-before-asking-for-review)
<!-- tocstop -->

## Give a pull request one intent, and a commit one step

A reviewer approves or rejects a pull request as a whole; each commit is one
step towards it.

**Why:** a pull request with two intents cannot be approved for one of them.
See [Small, reviewable changes](../philosophy.md#small-reviewable-changes).

**Not checked:** it takes judgement: what counts as one intent or one step is a
reading of the change.

- **A commit on the branch** for whatever the pull request needs to be correct
  and complete: the preparatory refactoring, tests, docs, a fix for a problem
  the change exposes.
- **A pull request of its own** for work that could merge to `main` alone, or
  that a reviewer could approve while rejecting the rest: an unrelated bug fix,
  a dependency or tooling update, a rule change that needs its own discussion.
- **Split one intent** when its parts differ in risk
  ([general.md › Keep riskier changes structurally apart](general.md#keep-riskier-changes-structurally-apart)),
  touch an interface other repositories consume, or need to land at different
  times.
- **Split when it outgrows one review sitting**, roughly a few hundred
  hand-written lines; mechanical changes count for less. The preparatory
  refactoring can usually merge first.
- **Stack a pull request that depends on another**: base its branch on the
  other's, and say so in the description.
- **Decide about work found along the way when you find it**, since moving it
  later rewrites both branches. A small fix in code the branch touches is a
  commit before the change that needed it; anything else branches from `main`,
  with the current branch stacked on it if it depends on it.

## Keep refactoring apart from behaviour changes

A commit either changes behaviour or restructures code, never both.

**Why:** a refactoring is checked only for the absence of change, which the
unchanged tests confirm; a behaviour change is read line by line, and mixed in,
it hides among a hundred renamed lines.

**Not checked:** it takes judgement: whether a commit changes behaviour is a
reading of its diff.

- Mechanical changes (renames, moves, reformatting code the branch does not
  otherwise touch, regenerated files, lock updates) get their own commits, with
  the command in the message (`uv lock --upgrade-package httpx`), so the
  reviewer re-runs it. When the command runs a script written for the change,
  the branch carries the script too
  ([below](#commit-the-script-behind-a-scripted-change-then-remove-it)).
- Format the code a commit adds or changes in that same commit: run `mise run
  fmt` before committing. A separate formatting commit is only for code the
  branch did not otherwise change, such as adopting a formatter or upgrading
  one; formatting a commit's own lines afterwards is rework to fold, not a
  mechanical change.
- Put the preparatory refactoring first, then the change it makes easy.
- Aim for every commit to build and pass the checks, so `git bisect` stops
  somewhere meaningful. Readability wins a conflict (an interface change, then
  its callers); say in the message that the build is broken until the next
  commit, so whoever bisects knows to `git bisect skip` it.
- Check each commit, and the branch before review, as
  [workflow.md › Checking the work](workflow.md#checking-the-work) describes.

## Commit the script behind a scripted change, then remove it

When a script written for the change makes it (a codemod, a `sed` over the
tree, a generated rewrite), the pull request carries the script from start to
finish:

1. The first commit adds the script under `tmp-refactoring/` at the
   repository root.
2. Each commit the script makes gives, in its message, the exact command that
   made it (`python tmp-refactoring/rename_volume.py src tests`), run on the
   commit before it.
3. The last commit deletes `tmp-refactoring/`.

**Why:** the reviewer re-runs the command on the parent commit and compares the
result, rather than reading every changed line. `main` never keeps a one-off
script, but its history does, because a pull request merges with a merge commit
([below](#merge-with-a-merge-commit-not-a-squash-merge-or-a-rebase-merge)).

**Not checked:** a check is not written yet: it would fail a branch whose last
commit still holds `tmp-refactoring/`; the commands in messages take a reviewer.

- **The same directory in every project**, so a script left behind is easy to
  spot: `git ls-files tmp-refactoring` on the pull request's last commit
  prints nothing.
- **The script makes the same change on every run**: it reads only the tree
  and its arguments, with no prompt and no network.
- **The commits holding the script still pass `mise run preflight-quick`**
  ([workflow.md](workflow.md#check-each-commit-with-mise-run-preflight-quick)),
  so the script passes the project's linters too. ruff's `INP001` is off there
  ([python-tooling.md](../project-setup/python-tooling.md#lint-and-format-with-ruff)),
  and `iglootools repo lint-setup` leaves the script out when it asks for the
  git-variables hook, since no test runs it.
- **A script that could be useful again goes into `iglootools` instead**:
  when the same change applies to another project, or will recur in this one
  (a rename each upgrade of a dependency brings, a migration of a file
  format). A pull request to common adds the command
  ([iglootools-usage.md](../iglootools-usage.md#use-the-shared-command-instead-of-a-copied-script)),
  and once it is released, the project's commits give the `iglootools` command
  instead, with no `tmp-refactoring/`.

## Fold rework into the commit it corrects

A bug fixed later in the branch, a decision reversed, a name improved: each is
folded into the commit that introduced the code. Until the branch is merged, its
history is a draft.

**Why:** the reviewer never reads code a later commit deletes.

**Checked by:** `lint-commits`.

**Not checked:** it takes judgement: which commit a fix belongs in, and a `fix
lint` commit, are a reading of the history; the check sees only `fixup!`
subjects.

- Fold feedback the same way, from a linter, type checker, test, CI or reviewer:
  no `fix lint`, `fix tests` or `address review` commits for problems the branch
  introduced. Feedback that asks for a genuinely new step ("also handle the
  empty case") becomes its own commit, placed where it belongs.
- Fold a fix only into the commit that introduced the problem. A move, rename
  or extraction carries existing problems along (a lint finding where the
  linter now looks, a type error on a re-indented line); fixing them inside it
  makes a re-runnable commit one to read line by line. Give the cleanup its own
  commit (`style:`, `refactor:`), preferably before the move, or right after it
  if the problem only shows there. Run the same check at the base, or
  `git blame <base>` the line, to tell which.
- Mechanics: `git commit --fixup=<sha>`, then `git rebase --autosquash <base>`.
  `git commit --amend --no-edit` for the latest commit; `--fixup=amend:<sha>`
  when the correction also changes the target's message. With stacked branches,
  add `--update-refs` so every branch above moves too, and push each one.
- Push with `git push --force-with-lease`, which refuses to overwrite commits
  you have not seen. Rewrite only branches you own; coordinate with anyone who
  built on yours. Check the rewrite with `git range-diff @{upstream}...HEAD`
  before pushing (GitHub links each force-push to a comparison too), and after
  pushing in answer to a review, say on the pull request what changed.

## Merge with a merge commit, not a squash merge or a rebase merge

Land a pull request with GitHub's *Create a merge commit*, never *Squash and
merge* or *Rebase and merge*. This is about how the pull request lands, not how
the branch is kept: the branch is rebased onto `main` before review
([below](#rebase-and-clean-up-before-asking-for-review)), then merged with a
merge commit. The repository ruleset enforces the merge method.

**Why:** squash and rebase merges write new commits, so the reviewed ones never
reach `main`. A rebase merge copies each commit onto `main` with a new SHA, even
when the branch is already up to date. See
[Event-driven, append-only, replayable](../philosophy.md#event-driven-append-only-replayable).

**Not checked:** it concerns a GitHub setting outside the repository: the
ruleset holds it, and `iglootools repo github-settings` compares and applies
that ruleset.

- **History.** A merge keeps every reviewed commit for `blame` and `bisect`, and
  `git log --first-parent` still reads as one entry per pull request.
- **Safe branch deletion.** `git branch -d` and `--merged` see a merged branch;
  a squashed one needs `git branch -D`, which deletes unmerged work as readily.
- **Stacked pull requests.** The lower commits reach `main` under the same
  hashes, so the upper diff is unchanged; after a squash it shows the lower
  change again, and rebasing it conflicts with the copy.
- A messy branch is cleaned up before review
  ([below](#rebase-and-clean-up-before-asking-for-review)), not hidden by a
  squash.

## Write the subject as a Conventional Commit, and the body as the why

The subject starts with a
[Conventional Commits](https://www.conventionalcommits.org/) type (`feat:`,
`fix:`, `refactor:`, `style:`, `perf:`, `test:`, `docs:`, `build:`, `ci:`,
`chore:`, `revert:`) and
says what the commit does, in the imperative. The body explains *why*, as
[code comments](general.md#comment-why-never-what) do: the rejected
alternative, the constraint that forced the approach, the command behind a
mechanical change.

**Why:** the type tells the reviewer what to expect (`refactor:` promises no
change in behaviour), and the release workflow reads it to choose the version
bump
([pypi-publishing.md](../project-setup/pypi-publishing.md#let-the-release-workflow-pick-the-bump-from-conventional-commits)).

**Checked by:** `lint-commits` (`conventional-commit`).

- The message describes the commit as it finally is: when a fold changes what a
  commit does, update the message too.

## Write the message plainly, for someone reading the log

The subject is one line of 72 characters at most, with no closing period. After
the type, it starts in lower case, unless it starts with a name or code that is
written otherwise. A scope in parentheses names the area when the project has
several (`feat(workspace): ...`). The body follows a blank line, wraps at 72
characters, and is written in short, plain sentences, as
[writing.md](../documentation/writing.md) asks of every document.

**Why:** the subject is what `git log --oneline`, GitHub's commit lists and the
release notes show, and GitHub cuts it after 72 characters. A message is read
years later by someone who has only it and the diff.

**Checked by:** `lint-commits` (`subject-length`, `subject-period`).

- **Say what the reader cannot see in the diff**: why the change was needed,
  what it replaces, what was tried and rejected, and what is left for later.
  Never narrate the diff ("This commit changes X to Y").
- **Name the command behind a mechanical commit**, so the reviewer can run it
  again.
- **End with the trailers the project's attribution needs**, such as
  `Co-Authored-By:`, after a blank line.
- `lint-commits` checks the subject's length and its closing period.

## Write the pull request's title and description for its reviewer

The title is the pull request's intent, written as a commit subject is: a
Conventional Commit of 72 characters at most. The description tells the
reviewer what the pull request does and why, and how to read it:

```markdown
<What it does and why, in two to four plain sentences.>

- <One line per notable change, or per commit when the order matters.>

<How to review: the order, a command to re-run for a mechanical commit, what to
read closely. What is left out, and why. "Stacked on #<n>." when it is.>
```

**Why:** the reviewer reads the description before the first commit, and it
decides how they read the rest. It stays on the pull request after the merge,
where `git blame` leads whoever asks why the code is as it is.

**Not checked:** it concerns the pull request on GitHub, which no file in the
repository holds, and its description takes judgement.

- **Do not restate the diff or the commit messages.** Summarize them, and link
  to what explains more: an issue, an audit finding, an ADR.
- **Say what a user or another project must do**, such as a renamed task or an
  option that changed meaning, and what adopting it will change.
- **Say what was checked beyond CI**, when something was: a run against a real
  repository, a manual test.
- Write it plainly, as [writing.md](../documentation/writing.md) asks. Leave out
  headings for a description that fits on a screen.

## Keep the description true to the branch after every push

After each push to a branch with an open pull request, read the title and the
description again against the branch (`git log --reverse <base>..`), and update
them with `gh pr edit <pr> --title <title> --body-file <file>` when the push
changed what they describe. That happens after a rebase that drops or reorders
commits, a folded fixup that changes what a commit does, a new commit, or an
answer to a review.

**Why:** a stale description misleads the reviewer, who reads it first, and
nothing fails when it drifts. A rewritten history makes drift likely, since the
commits the description summarized may no longer exist.

**Not checked:** it is a step after each push, which no file records; the
plugin's hook only reminds of it.

- The plugin's hook reminds Claude Code of this after every `git push` to a
  branch that has an open pull request.
- After a push in answer to a review, also say on the pull request what
  changed, as
  [Fold rework into the commit it corrects](#fold-rework-into-the-commit-it-corrects)
  asks.

## Type a change users read as `feat:` or `fix:`, never `docs:`

`docs:` is for the documents about the project: its README, its guidelines, its
`docs/`, its comments. Where documents are what the project ships to its users,
such as the pages of a website, a change to them is a change to the product:
`feat:` for new content, `fix:` for a correction, as for code. The same holds
for any change a user sees, whatever file carries it.

**Why:** the release workflow cuts a release for a `feat:` or a `fix:`, and
none for a `docs:`. Typed `docs:`, a corrected date or a new page stays
unpublished until some later commit happens to release it, and the release notes
leave it out.

**Checked by:** `lint-commits` (`docs-published`).

- Such a project names the files users read with `--published` on its
  [`lint-commits` task](#check-the-messages-with-lint-commits), which then fails
  a `docs:` commit that changes one.
- A commit changing both the published files and the project's own documents is
  typed by the published change: `fix(content): ...`.

## Mark no commit as breaking before 1.0.0

While a project is at `0.x.y`, a commit that breaks its interface (a renamed or
dropped command, option, function, endpoint or file format) takes a plain
`feat:` or `fix:` subject, with no `!` and no `BREAKING CHANGE:` footer. Its
body says what broke and what replaces it. Going to 1.0.0 is a deliberate
decision that the interface is stable, released by hand. From then on, every
break is marked, and releases a major.

**Why:** [semantic versioning](https://semver.org/#spec-item-4) expects a 0.x
interface to change at any time, so a break there needs no major. The release
workflows cannot tell 0.x apart: they turn the first `!` into 1.0.0, declaring
stable an interface nobody decided was.

**Checked by:** `lint-commits` (`breaking-before-1`).

- **The body is the changelog's only notice of the break.** Without a `!`, the
  release notes list the commit among the others, so its subject and body have
  to say what a user must change.
- How a Python package releases 1.0.0 by hand is in
  [pypi-publishing.md](../project-setup/pypi-publishing.md#pick-the-bump-by-hand-when-the-commits-undersell-the-change).

## Check the messages with `lint-commits`

The `lint-commits` check runs
[`iglootools repo lint-commits`](../iglootools-usage.md) in every project, as
part of `lint`.

**Why:** a message is the one part of a commit no other lint reads, and the
release workflow trusts it: a subject it cannot parse leaves the change out of
the bump, and a `!` before 1.0.0 releases 1.0.0.

**Checked by:** `lint-commits`.

- It reads the commits since the branch left origin's default branch (`--base`
  names another), merges left out, each finding naming its rule:

  <!-- BEGIN RULES: generated by `mise run rule-tables`, do not edit by hand -->

  | Rule | Checks |
  |---|---|
  | `conventional-commit` | [The subject is a Conventional Commit](#write-the-subject-as-a-conventional-commit-and-the-body-as-the-why) of a type listed there |
  | `unfolded-fixup` | [No `fixup!`, `squash!` or `amend!` commit is left](#rebase-and-clean-up-before-asking-for-review) |
  | `docs-published` | [No `docs:` commit changes a file users read](#type-a-change-users-read-as-feat-or-fix-never-docs), as named by `--published GLOB` (repeat for several) |
  | `breaking-before-1` | [No `!` or `BREAKING CHANGE:` footer](#mark-no-commit-as-breaking-before-100) while no release tag reached is 1.0.0 or later |
  | `subject-length` | [The subject is 72 characters at most](#write-the-message-plainly-for-someone-reading-the-log) |
  | `subject-period` | [The subject does not end with a period](#write-the-message-plainly-for-someone-reading-the-log) |

  <!-- END RULES -->

- A project that publishes documents to its users lists their globs, relative
  to the root, in pyproject.toml:

  ```toml
  [tool.iglootools.git]
  published = ["content/**"]
  ```

- On the default branch, and in a shallow clone that lacks the base, it has
  nothing to check and passes.

## Rebase and clean up before asking for review

While you work, commit however is useful: checkpoints, experiments, `wip`.
Before opening the pull request or marking a draft ready, turn them into the
sequence described above.

**Why:** the reviewer reads the branch one commit at a time, and every commit
reaches `main`.

**Checked by:** `lint-commits` (`unfolded-fixup`).

- Rebase onto the current `main` (`git fetch && git rebase origin/main`), so the
  change is reviewed against what it merges into and its author resolves the
  conflicts; never merge `main` into the branch.
- Reorder, split, fold and reword until each commit is one step with a fitting
  message: `git rebase -i origin/main`, or without an interactive editor,
  `git reset origin/main` and commit again step by step, staging by path.
- Read the branch as the reviewer will (`git log --reverse --stat <base>..`,
  then each diff): one concern per commit, messages that match their diffs, no
  commit undoing part of an earlier one.
- `git log --format=%s <base>.. | grep -E '^(fixup|squash|amend)! '` must print
  nothing: an unfolded fixup looks finished until someone reads its subject.
- Commits added to a pull request already open go through the same pass before
  they are pushed: fold the ones that rework an earlier commit into it, and read
  the branch again. A branch under review is still a draft.
