# Auditing a Codebase

What an iglootools audit looks for, how it rates and reports what it finds, and
how the findings are fixed. Read it before running or changing an audit, fixing
a finding from an audit report, or reviewing a pull request by hand, which can
use the categories as a checklist. The plugin's `audit-pr`, `audit-pr-stack` and
`audit-full` skills and the `auditor` agent they start follow it.

<!-- toc -->
**On this page**

- [Report problems; fix them only when asked](#report-problems-fix-them-only-when-asked)
- [Run `audit-pr` before review](#run-audit-pr-before-review)
- [Categories](#categories)
  - [File each finding under exactly one category](#file-each-finding-under-exactly-one-category)
  - [Run every category in `audit-pr`, and all but `HIST` in `audit-full`](#run-every-category-in-audit-pr-and-all-but-hist-in-audit-full)
  - [Record a broken guideline on the finding, not as `GUIDE`](#record-a-broken-guideline-on-the-finding-not-as-guide)
  - [Check whether each documented exception's retirement condition holds](#check-whether-each-documented-exceptions-retirement-condition-holds)
- [Rating a finding](#rating-a-finding)
  - [Rate severity by the impact if the finding is left alone](#rate-severity-by-the-impact-if-the-finding-is-left-alone)
  - [Mark confidence, and have a second auditor try to disprove `critical` and `high`](#mark-confidence-and-have-a-second-auditor-try-to-disprove-critical-and-high)
  - [Give an `audit-pr` finding its origin](#give-an-audit-pr-finding-its-origin)
- [The report](#the-report)
  - [Write the report to `.iglootools/audits/<timestamp>-<scope>.md`](#write-the-report-to-iglootoolsauditstimestamp-scopemd)
  - [Lay the report out for navigating](#lay-the-report-out-for-navigating)
  - [State coverage, never imply it](#state-coverage-never-imply-it)
  - [Report what an auditor notices beyond its brief](#report-what-an-auditor-notices-beyond-its-brief)
  - [Post an `audit-pr` report's findings on its pull request, as a checklist](#post-an-audit-pr-reports-findings-on-its-pull-request-as-a-checklist)
- [Fixing findings](#fixing-findings)
  - [Ask for fixes by ID, category or severity](#ask-for-fixes-by-id-category-or-severity)
  - [Fold a fix with an origin into that commit; give the rest their own](#fold-a-fix-with-an-origin-into-that-commit-give-the-rest-their-own)
  - [Describe the problem in the commit message, not the ID](#describe-the-problem-in-the-commit-message-not-the-id)
  - [Update the finding's status with the fix, in the report and on the pull request](#update-the-findings-status-with-the-fix-in-the-report-and-on-the-pull-request)
  - [Answer a finding you disagree with by `won't fix` or a documented exception](#answer-a-finding-you-disagree-with-by-wont-fix-or-a-documented-exception)
<!-- tocstop -->

## Report problems; fix them only when asked

An audit reports problems and changes nothing. Fixing is a separate step, asked
for finding by finding ([Fixing findings](#fixing-findings)).

**Why:** each fix is then a change someone chose, not a side effect of looking.

**Not checked:** it is a step of the audit, which no file records.

## Run `audit-pr` before review

Run it before a pull request is reviewed, and again before it merges if the
branch has changed much. It is a judgment call, not a gate.

**Why:** problems found before review cost a fold; found after merge, a new
pull request.

**Not checked:** it is a judgement call made before review, and no file records
that an audit ran.

## Categories

### File each finding under exactly one category

The ID prefix is the category's short name, and the categories appear in this
order in a report, functional first.

**Why:** a finding counted under two categories inflates the report and is
fixed twice.

**Not checked:** it takes judgement: which category a finding belongs to is a
reading of the finding.

| ID | Category | Looks for |
|---|---|---|
| `BUG` | Correctness | Logic errors, unhandled edge cases, wrong results, race conditions, off-by-one and boundary mistakes, behaviour that contradicts the docs or the tests |
| `ERR` | Error handling | Silent failures, swallowed or over-broad exceptions, errors that leave the core as prose instead of structured data, missing input or configuration validation, retries without idempotency, failure modes of external calls |
| `DATA` | Data integrity | Operations that are not idempotent, in-place mutation where the design is append-only, state stored that should be derived, destructive operations without an explicit opt-in, crash recovery that leaves partial state |
| `SEC` | Security | Interpolated text not escaped for the language it lands in (shell, terminal markup, HTML, Markdown, SQL), commands built as strings, secrets in code, logs or cleartext files rather than a secret store, workflow `permissions` broader than needed, actions or tools not pinned |
| `PERF` | Performance | Needless algorithmic cost, unbounded memory, repeated I/O or subprocess calls in loops, heavy imports on the CLI start-up path |
| `TEST` | Tests | Behaviour with no test, tests that pin the implementation instead of the behaviour, patching where a decider or an injected fake would do, or outside the documented exceptions, tests that cannot fail |
| `ARCH` | Architecture and boundaries | Low cohesion or high coupling, import cycles, edges an import-linter contract forbids or should forbid, a layer-first tree, core code that imports `rich` or `typer`, abstractions with no domain concept behind them |
| `DEPS` | Dependencies and build | Unpinned versions, lock files nothing checks, pins no updater reads, unused or vulnerable dependencies, CI that diverges from local development |
| `MAINT` | Maintainability | Functions that are too long or do several things, procedural style where the guidelines ask for functional, imprecise names, duplication, dead code, comments that say *what* instead of *why*, missing type annotations |
| `OPS` | Operability and CLI experience | Missing logging or inspection tooling, no dry-run or preflight check where one is needed, commands that do not point to each other, error messages that do not say what to do next, absolute paths where relative ones are expected |
| `DOC` | Documentation | Docs that contradict the code, missing reference or contributor docs, documentation that is only in agent configuration, generated references not checked |
| `GUIDE` | Guideline conformance | Only what fits no other category: a deviation from a shared or project rule that is not documented as an exception, and a documented exception whose retirement condition now holds |
| `HIST` | Commit history | `audit-pr` only. Any rule in [git.md](../coding/git.md) the branch breaks: a commit that belongs in its own pull request, refactoring mixed with behaviour, rework or a fix-up never folded in, a message that does not match its diff |

### Run every category in `audit-pr`, and all but `HIST` in `audit-full`

Either skill takes `only:` or `skip:` to narrow the set. `audit-full` refuses
`only:HIST`.

**Why:** commit history can be fixed only on a branch, by rebasing before the
merge. On `main` it is append-only, so a full audit would pay to read every
commit for findings nobody can act on.

**Not checked:** it is a step of the audit, which no file records.

### Record a broken guideline on the finding, not as `GUIDE`

An overlong function is `MAINT`, and its rule cites
`coding/general.md › Keep functions short, at one level of abstraction`.
`GUIDE` holds only divergences about the rules themselves.

**Why:** filing it under `GUIDE` as well would count it twice.

**Not checked:** it takes judgement: whether a divergence is about a rule
itself, or a finding of another category, is a reading of it.

### Check whether each documented exception's retirement condition holds

Every exception names the condition that retires it
([applying-the-guidelines.md](../applying-the-guidelines.md#name-the-condition-that-retires-it)).
The audit checks whether it now holds: the dependency published wheels, the plan
was upgraded.

**Why:** nothing else checks.

**Not checked:** it takes judgement, and most conditions concern things outside
the repository, such as a dependency's wheels or a plan.

## Rating a finding

### Rate severity by the impact if the finding is left alone

| Severity | Meaning |
|---|---|
| `critical` | Data loss, an exploitable security hole, or a broken release or build |
| `high` | Wrong behaviour a user will hit, or a failure that goes unreported |
| `medium` | A latent bug under conditions that are plausible but not routine, or debt that makes the next change in that area harder |
| `low` | Polish: a better name, a clearer message, a small simplification |

**Why:** the reader fixes in order of impact, not of discovery.

**Not checked:** it takes judgement: the impact of leaving a finding alone is an
assessment, not a fact in a file.

### Mark confidence, and have a second auditor try to disprove `critical` and `high`

`confirmed` when the auditor reproduced the finding or traced it end to end
through the code, `plausible` when the reasoning holds but was not traced all
the way. A `critical` or `high` finding goes to a second auditor that tries to
disprove it before it reaches the report: one that does not survive is dropped,
one that survives unproven stays `plausible`.

**Why:** the most severe findings are the ones acted on first, so a false one
costs the most.

**Not checked:** it is a step of the audit, and whether a finding was traced end
to end takes judgement.

### Give an `audit-pr` finding its origin

The commit on the branch that introduced the problem, or `pre-existing` when it
is already present at the base.

**Why:** it is the ownership test from
[git.md](../coding/git.md#fold-rework-into-the-commit-it-corrects), and it
decides how the finding is fixed.

**Not checked:** it takes judgement: which commit introduced a problem is a
reading of the branch's history.

## The report

### Write the report to `.iglootools/audits/<timestamp>-<scope>.md`

At the project root, for example
`.iglootools/audits/20261114T093012Z-pr-feat-sync-retries.md` or
`.iglootools/audits/20261114T161540Z-full.md`. The timestamp is UTC in ISO 8601
basic format. The conversation shows only the summary and the path.

**Why:** the reports list in the order they were written, and as working
documents rather than project history they stay out of Git: `.iglootools/` is
in the committed `.gitignore`
([repository.md](../project-setup/repository.md#ignore-os-and-editor-cruft-and-generated-iglootools-output-in-the-committed-gitignore)).

**Not checked:** the report stays out of Git, under the ignored `.iglootools/`,
so no check of the repository sees it.

### Lay the report out for navigating

In GitHub, in an editor's Markdown preview, or as plain text, as
[templates/audit-report.md.template](templates/audit-report.md.template)
shows for a branch with one finding.

**Why:** a reader jumps from the summary to a finding to the line of code and
back, and cites a finding by a link that does not break.

**Not checked:** the report stays out of Git, under the ignored `.iglootools/`,
so no check of the repository reads it.

- **IDs** are the category prefix and a number, numbered by severity within the
  category, so `SEC-1` is the most severe security finding. They are assigned
  once and never renumbered: a fixed finding keeps its ID.
- **Anchors** are explicit (`<a id="SEC-1">`), so a link survives a reworded
  title.
- **Locations** are relative to the report file (`../../<path>`) with a
  `#L<line>` anchor, so they open in an editor and at the line on GitHub.
- **Rules** link to the rule's own heading at the plugin version applied, so a
  later change to the guideline does not change what the finding cited.

### State coverage, never imply it

"No findings in" lists the categories audited that came back clean. "Not
audited" lists what was skipped and why: a category left out on request, an
auditor that failed or ran out of turns.

**Why:** a gap must never read as a clean result.

**Not checked:** the report stays out of Git, and whether a gap reads as a clean
result takes judgement.

### Report what an auditor notices beyond its brief

- **In another auditor's category**: a finding like any other, `plausible`
  unless confirmed, so it can be fixed by ID.
- **Outside the scope** (another repository, paths not asked for, categories
  not run): a final "Outside the scope" list, a location and one line each, with
  no ID and no severity. Run an audit over it to turn them into findings.

**Why:** a problem dropped because it was off-brief is lost; one given a
severity nobody audited is overstated.

**Not checked:** it takes judgement: what an auditor notices off its brief, and
where it belongs, is a reading of it.

### Post an `audit-pr` report's findings on its pull request, as a checklist

When the branch audited has an open pull request, the audit posts one comment
on it: the summary counts, then one checkbox per finding with its ID, severity,
title and location, as
[templates/audit-comment.md.template](templates/audit-comment.md.template)
shows. The report's header gives the comment's URL. A branch with no pull
request gets no comment, and `audit-full` never posts one.

**Why:** the reviewer reads the pull request, not the report, which stays on the
machine that ran the audit. The checklist shows them what was found and what is
left, without asking.

**Not checked:** the comment lives on GitHub, outside the repository.

- **One comment per report.** A later audit of the same pull request posts its
  own, and leaves the earlier one as it is.
- **A clean audit posts too**, saying what was audited and that nothing was
  found, so a missing comment never reads as a clean result.
- **Locations link to the audited commit on GitHub**, when it is the pull
  request's head. When the branch has commits not yet pushed, they are plain
  text, and the comment says which commit was audited.
- **The report stays the full record.** The comment folds each finding's
  scenario and fix under a `<details>` element, and leaves out the report's
  "No findings in" line and its "Outside the scope" list.

## Fixing findings

### Ask for fixes by ID, category or severity

"Fix SEC-1 and ERR-2", "fix all ARCH", "fix every high". Whoever fixes them
reads the report first and follows [git.md](../coding/git.md).

**Why:** each fix is a change chosen from the report, not a sweep.

**Not checked:** it is how a person asks for fixes, which no file records.

### Fold a fix with an origin into that commit; give the rest their own

- **An `audit-pr` finding with an origin commit** is a problem the branch
  introduced: fold its fix into that commit with `git commit --fixup=<sha>` and
  `git rebase --autosquash`.
- **A `pre-existing` finding, or any `audit-full` finding,** gets a commit of
  its own. Mechanical fixes across one category (a rename, a formatting rule)
  can share one.

**Why:** the reviewer never reads a problem a later commit fixes, and a branch's
fixes stay apart from older code.

**Checked by:** `lint-commits`.

**Not checked:** it takes judgement whether a fix belongs to its origin commit;
`unfolded-fixup` only catches a `fixup!` commit left unfolded.

### Describe the problem in the commit message, not the ID

**Why:** an ID means something only inside one report, and the history outlives
it.

**Not checked:** a check is not written yet: it would look for a finding's ID,
such as `SEC-1`, in the branch's commit messages.

### Update the finding's status with the fix, in the report and on the pull request

In the report's index and in its section: `fixed in <sha>`, or
`won't fix: <reason>`. When the report was posted on a pull request, check the
finding's box in that comment too, with the same status after it, once the fix
is pushed. Never delete a finding from a report or from the comment.

**Why:** the IDs stay stable, and both the report and the pull request show what
is left. A box left unchecked tells the reviewer a fixed problem is still open.

**Not checked:** the report stays out of Git and the comment lives on GitHub, so
no check of the repository sees either.

- **The SHA is the one the fix has once it is in place on the branch**: after
  `git rebase --autosquash` for a fixup, since folding rewrites the commit it
  lands in. A later rebase does not change the status already written.
- **Edit the comment through the API**, from its URL in the report's header:
  read its body with
  `gh api repos/{owner}/{repo}/issues/comments/<id> --jq .body > <file>`, change
  `- [ ]` to `- [x]` on the finding's line and add the status, then write it
  back with
  `gh api --method PATCH repos/{owner}/{repo}/issues/comments/<id> -F body=@<file>`.
- **Check each box as its fix is pushed**, not at the end of a batch, so a
  session that stops halfway leaves the comment true.

### Answer a finding you disagree with by `won't fix` or a documented exception

Never edit around the rule. Either the finding is wrong, and gets
`won't fix: <reason>`, or the project records an exception as
[Documented Exceptions](../applying-the-guidelines.md#documented-exceptions)
describes.

**Why:** code edited around a rule hides the disagreement that the rule or the
finding should settle.

**Not checked:** it takes judgement: code edited around a rule looks like any
other change until someone reads why.
