---
description: Audit the current branch's changes against its base — bugs, error handling, data integrity, security, performance, tests, architecture, dependencies, maintainability, operability, documentation, guideline conformance and commit history — with parallel auditor agents, and write a navigable Markdown report with an ID for every finding. Start it only when the user asks for it: it runs several agents and takes a while.
argument-hint: "[base-ref] [only:CAT,CAT | skip:CAT,CAT]"
---

Audit the commits on this branch that are not on its base. Arguments: $ARGUMENTS

## 1. Establish the scope

1. The pull request is the current branch's open one, if any:
   `gh pr view --json number,state,baseRefName`, with `state` `OPEN`. With
   none, or without `gh`, the audit posts no comment.
2. The base is the ref given in the arguments. Otherwise it is the pull
   request's base (`baseRefName` above, as `origin/<name>`), and otherwise the
   default branch (`git symbolic-ref --short refs/remotes/origin/HEAD`). Run
   `git fetch` first, so the base is current.
3. The range runs from `git merge-base <base> HEAD` to `HEAD`. With no commits
   in it, say so and stop.

## 2. Audit the range

Follow `${CLAUDE_PLUGIN_ROOT}/audit/branch-range.md` with the
merge-base as `<base>`, `HEAD` as `<head>`, the repository root as the
directory that has it checked out, and the pull request found above as the one
to post the findings on.
