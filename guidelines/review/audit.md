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
  - [Run every category in `audit-pr`, and all but `hist` in `audit-full`](#run-every-category-in-audit-pr-and-all-but-hist-in-audit-full)
  - [Record a broken guideline on the finding, not as `guide`](#record-a-broken-guideline-on-the-finding-not-as-guide)
  - [Review documentation for conformance, completeness and accuracy](#review-documentation-for-conformance-completeness-and-accuracy)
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

**Not checked:** process.

## Run `audit-pr` before review

Run it before a pull request is reviewed, and again before it merges if the
branch has changed much. It is a judgment call, not a gate.

**Why:** a problem found before review costs a fold; one found after the merge
costs a new pull request.

**Not checked:** judgement.

## Categories

### File each finding under exactly one category

The ID prefix is the category's short name, in lower-case kebab-case
(`doc-acc-1`), and the categories appear in this order in a report, functional
first.

**Why:** a finding counted under two categories inflates the report and is
fixed twice.

**Not checked:** judgement.

| ID | Category | Looks for |
|---|---|---|
| `bug` | Correctness | Logic errors, unhandled edge cases, wrong results, race conditions, off-by-one and boundary mistakes, behaviour that contradicts the docs or the tests |
| `err` | Error handling | Silent failures, swallowed or over-broad exceptions, errors that leave the core as prose instead of structured data, missing input or configuration validation, retries without idempotency, failure modes of external calls |
| `data` | Data integrity | Operations that are not idempotent, in-place mutation where the design is append-only, state stored that should be derived, destructive operations without an explicit opt-in, crash recovery that leaves partial state |
| `sec` | Security | Interpolated text not escaped for the language it lands in (shell, terminal markup, HTML, Markdown, SQL), commands built as strings, secrets in code, logs or cleartext files rather than a secret store, workflow `permissions` broader than needed, actions or tools not pinned |
| `perf` | Performance | Needless algorithmic cost, unbounded memory, repeated I/O or subprocess calls in loops, heavy imports on the CLI start-up path |
| `test` | Tests | Behaviour with no test, tests that pin the implementation instead of the behaviour, patching where a decider or an injected fake would do, or outside the documented exceptions, tests that cannot fail |
| `arch` | Architecture and boundaries | Low cohesion or high coupling, import cycles, edges an import-linter contract forbids or should forbid, a layer-first tree, core code that imports `rich` or `typer`, abstractions with no domain concept behind them |
| `deps` | Dependencies and build | Unpinned versions, lock files nothing checks, pins no updater reads, unused or vulnerable dependencies, CI that diverges from local development |
| `maint` | Maintainability | Functions that are too long or do several things, procedural style where the guidelines ask for functional, imprecise names, duplication, dead code, comments that say *what* instead of *why*, missing type annotations |
| `ops` | Operability and CLI experience | Missing logging or inspection tooling, no dry-run or preflight check where one is needed, commands that do not point to each other, error messages that do not say what to do next, absolute paths where relative ones are expected |
| `doc-acc` | Documentation accuracy | Documents that contradict the code: a command, path, name, default, example or described behaviour that is wrong |
| `doc-comp` | Documentation completeness | What the code does and no document covers, a missing reference or contributor document |
| `doc-conf` | Documentation conformance | Documents that break the guidelines for their kind or their place, documentation that is only in agent configuration, generated references not checked |
| `guide` | Guideline conformance | Only what fits no other category: a deviation from a shared or project rule that is not documented as an exception, and a documented exception whose retirement condition now holds |
| `hist` | Commit history | `audit-pr` only. Any rule in [git.md](../coding/git.md) the branch breaks: a commit that belongs in its own pull request, refactoring mixed with behaviour, rework or a fix-up never folded in, a message that does not match its diff |

### Run every category in `audit-pr`, and all but `hist` in `audit-full`

Either skill takes `only:` or `skip:` to narrow the set, where `doc` stands for
the three `doc-` categories. `audit-full` refuses `only:hist`.

**Why:** on `main` the commit history is append-only, so a full audit would read
every commit for findings nobody can act on.

**Not checked:** process.

### Record a broken guideline on the finding, not as `guide`

An overlong function is `maint`, and its rule cites
`coding/general.md › Keep functions short, at one level of abstraction`.
`guide` holds only divergences about the rules themselves.

**Why:** filing it under `guide` as well would count it twice.

**Not checked:** judgement.

### Review documentation for conformance, completeness and accuracy

Review each document in scope along three axes, one at a time. Each axis is a
category of its own:

| Axis | Category | Question | Compare the document with |
|---|---|---|---|
| Conformance | `doc-conf` | Is it written as its kind asks? | the rules for every kind and for its own in [writing.md](../documentation/writing.md), its file under [documents/](../documentation/README.md) when it has one, and [layout.md](../documentation/layout.md) |
| Completeness | `doc-comp` | Does it cover what the code does? | the code, starting from the code: each command, setting, concept, behaviour and workflow has its place in the documents [layout.md](../documentation/layout.md#write-the-documents-the-projects-shape-calls-for-one-name-per-role) lists |
| Accuracy | `doc-acc` | Is what it says true? | the code, starting from the document: each command, path, name, default, example and described behaviour |

**Why:** each axis misses what the others find. A well-written document can be
wrong, and reading only the document never shows what it leaves out.

**Not checked:** judgement.

- **Settle the document's kind first**, from
  [the table of kinds](../documentation/writing.md#the-kinds). When it seems to
  have two, apply
  [Write one kind per document](../documentation/writing.md#write-one-kind-per-document).

- **Judge completeness by the kind.** A reference covers everything. A tutorial
  or a how-to guide covers its task, and leaving the rest out is correct.

- **The documents that describe the code in scope are in scope too**, whether
  or not the branch edited them or the paths given include them.
  [layout.md › Update every document a change reaches](../documentation/layout.md#update-every-document-a-change-reaches)
  says which ones.

- **Review the source of a generated reference, not its match with the code.**
  Every build checks that text marked as
  [generated](../documentation/layout.md#generate-references-from-the-code-and-check-them)
  matches its source, but not that the source is true:
  - `doc-acc`: a help text, docstring or field description that is wrong about
    what the code does.
  - `doc-comp`: what the generator leaves out, such as a field with no
    description, or behaviour only prose can explain.
  - `doc-conf`: a layout problem, reported once against the generator; a
    reference kept by hand that could be generated.

  The fix is to the source or the generator, never to the generated text. What
  is written by hand around it is reviewed like any other document.

- **A record is accurate to its date.** An old decision the code has since left
  behind is not a finding, unless its status still says it holds.

- **When a document and the code disagree, decide which one is wrong**:
  `doc-acc` when it is the document, `bug` when it is the code. When nothing
  settles it, file it as `doc-acc`, `plausible`, and say so in the scenario.

- **Rate a wrong or missing statement by what happens to a reader who relies on
  it**: a how-to step that loses data is `critical`, a stale name that misleads
  nobody is `low`.

### Check whether each documented exception's retirement condition holds

Every exception names the condition that retires it
([applying-the-guidelines.md](../applying-the-guidelines.md#name-the-condition-that-retires-it)).
The audit checks whether it now holds: the dependency published wheels, the plan
was upgraded.

**Why:** nothing else checks.

**Not checked:** judgement.

## Rating a finding

### Rate severity by the impact if the finding is left alone

| Severity | Meaning |
|---|---|
| `critical` | Data loss, an exploitable security hole, or a broken release or build |
| `high` | Wrong behaviour a user will hit, or a failure that goes unreported |
| `medium` | A latent bug under conditions that are plausible but not routine, or debt that makes the next change in that area harder |
| `low` | Polish: a better name, a clearer message, a small simplification |

**Why:** the reader fixes in order of impact, not of discovery.

**Not checked:** judgement.

### Mark confidence, and have a second auditor try to disprove `critical` and `high`

`confirmed` when the auditor reproduced the finding or traced it end to end
through the code, `plausible` when the reasoning holds but was not traced all
the way. A `critical` or `high` finding goes to a second auditor that tries to
disprove it before it reaches the report: one that does not survive is dropped,
one that survives unproven stays `plausible`.

**Why:** the most severe findings are the ones acted on first, so a false one
costs the most.

**Not checked:** process.

### Give an `audit-pr` finding its origin

The commit on the branch that introduced the problem, or `pre-existing` when it
is already present at the base.

**Why:** it is the ownership test from
[git.md](../coding/git.md#fold-rework-into-the-commit-it-corrects), and it
decides how the finding is fixed.

**Not checked:** judgement.

## The report

### Write the report to `.iglootools/audits/<timestamp>-<scope>.md`

At the project root, for example
`.iglootools/audits/20261114T093012Z-pr-feat-sync-retries.md` or
`.iglootools/audits/20261114T161540Z-full.md`. The timestamp is UTC in ISO 8601
basic format. The conversation shows only the summary and the path.

**Why:** the reports list in the order they were written, and stay out of Git,
since they are working documents: `.iglootools/` is in the committed
`.gitignore`
([repository.md](../project-setup/repository.md#list-what-every-project-ignores-in-the-committed-gitignore)).

**Not checked:** outside the repository.

### Lay the report out for navigating

In GitHub, in an editor's Markdown preview, or as plain text, as
[templates/audit-report.md.template](templates/audit-report.md.template)
shows for a branch with one finding.

**Why:** a reader jumps from the summary to a finding to the line of code and
back, and cites a finding by a link that does not break.

**Not checked:** outside the repository.

- **IDs** are the category prefix and a number, numbered by severity within the
  category, so `sec-1` is the most severe security finding. They are assigned
  once and never renumbered: a fixed finding keeps its ID.
- **Anchors** are explicit (`<a id="sec-1">`), so a link survives a reworded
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

**Not checked:** outside the repository.

### Report what an auditor notices beyond its brief

- **In another auditor's category**: a finding like any other, `plausible`
  unless confirmed, so it can be fixed by ID.
- **Outside the scope** (another repository, paths not asked for, categories
  not run): a final "Outside the scope" list, a location and one line each, with
  no ID and no severity. Run an audit over it to turn them into findings.

**Why:** a problem dropped because it was off-brief is lost; one given a
severity nobody audited is overstated.

**Not checked:** judgement.

### Post an `audit-pr` report's findings on its pull request, as a checklist

When the branch audited has an open pull request, the audit posts one comment
on it: the summary counts, then one checkbox per finding with its ID, severity,
title and location, as
[templates/audit-comment.md.template](templates/audit-comment.md.template)
shows. The report's header gives the comment's URL. A branch with no pull
request gets no comment, and `audit-full` never posts one.

**Why:** the reviewer reads the pull request, not the report, which stays on the
machine that ran the audit.

**Not checked:** outside the repository.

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

"Fix sec-1 and err-2", "fix all arch", "fix every high". Whoever fixes them
reads the report first and follows [git.md](../coding/git.md).

**Why:** each fix is then a change someone chose, not a sweep.

**Not checked:** process.

### Fold a fix with an origin into that commit; give the rest their own

- **An `audit-pr` finding with an origin commit** is a problem the branch
  introduced: fold its fix into that commit with `git commit --fixup=<sha>` and
  `git rebase --autosquash`.
- **A `pre-existing` finding, or any `audit-full` finding,** gets a commit of
  its own. Mechanical fixes across one category (a rename, a formatting rule)
  can share one.

**Why:** the reviewer never reads a problem a later commit fixes, and a branch's
fixes stay apart from older code.

**Checked by:** `lint-commits`. **Not checked:** judgement.

### Describe the problem in the commit message, not the ID

**Why:** an ID means something only inside one report, and the history outlives
it.

**Not checked:** not written yet.

### Update the finding's status with the fix, in the report and on the pull request

In the report's index and in its section: `fixed in <sha>`, or
`won't fix: <reason>`. When the report was posted on a pull request, check the
finding's box in that comment too, with the same status after it, once the fix
is pushed. Never delete a finding from a report or from the comment.

**Why:** the report and the pull request then both show what is left.

**Not checked:** outside the repository.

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

**Not checked:** judgement.
