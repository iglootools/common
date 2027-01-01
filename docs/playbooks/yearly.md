# Yearly Maintenance

How whoever maintains the iglootools projects keeps them consistent with common,
and with the conventions their users know, once a year: what the projects repeat
moves into common, exceptions that have served their purpose go, the guidelines
and the linters are reviewed as a whole and made stricter where they can be, and
the CLIs still behave as their users expect. The weekly and monthly passes are
in [weekly.md](weekly.md) and [monthly.md](monthly.md).

**Prerequisites:** the workspace synced, as
[weekly.md](weekly.md#bring-the-workspace-up-to-date) does, and a Claude Code
session opened in common's checkout for the consistency audits.

<!-- toc -->
**On this page**

- [Audit the projects against common](#audit-the-projects-against-common)
- [Review the guidelines as a whole](#review-the-guidelines-as-a-whole)
- [Make the linters stricter](#make-the-linters-stricter)
- [Retire the exceptions that no longer hold](#retire-the-exceptions-that-no-longer-hold)
- [Review the CLIs against open-source conventions](#review-the-clis-against-open-source-conventions)
- [Move the Python version](#move-the-python-version)
- [Check the credentials and the repository settings](#check-the-credentials-and-the-repository-settings)
- [Rerun the tutorials](#rerun-the-tutorials)
<!-- tocstop -->

## Audit the projects against common

In common's checkout:

```text
/audit-consistency-guidelines
/audit-consistency-build
```

Fix the findings as
[usage.md](../usage.md#check-the-projects-against-common) describes. A
`promote` lands in common, gets released and adopted everywhere, and only then
leaves each project.

## Review the guidelines as a whole

The guidelines grow one rule at a time, each written for the change at hand.
Once a year, read them together, in common's checkout, from
[guidelines/README.md](../../guidelines/README.md) down, every file in full:

- **Consistency**: no two rules contradict each other, no rule is stated in two
  files rather than cited, and each concept has one name everywhere (an
  *index*, not a *map*; the *interactive* workflow, not *exploratory*).
- **Placement**: each rule is at the level it applies to, as
  [documents/guidelines.md](../../guidelines/documentation/documents/guidelines.md#place-each-rule-at-the-level-of-modularity-it-applies-to)
  describes, and each index row still names the changes that should send a
  reader to its file.
- **Shape and wording**: each rule is headed by the rule, gives its **Why:**,
  and is written plainly, as
  [writing.md](../../guidelines/documentation/writing.md#write-plainly-in-short-sentences-and-common-words)
  asks.
- **Prose a check could hold**: for each rule held only in prose, ask whether a
  `lint-*` task, an `iglootools` rule or a test could hold it now, as
  [Let a check hold what a check can enforce](../../guidelines/documentation/documents/guidelines.md#let-a-check-hold-what-a-check-can-enforce)
  asks.
- **Gaps**: the concerns
  [cross-cutting-concerns/overview.md](../../guidelines/cross-cutting-concerns/overview.md)
  lists with no rules yet, and the findings the audits keep reporting under the
  same category.

A Claude Code session in common's checkout can do the first pass: ask it for
these five checks over `guidelines/`, as findings with the file and heading of
each. Fix them in common, release, and adopt.

## Make the linters stricter

Each linter's configuration is a set of decisions made when it was set up. A
year later, the code has changed, the tools have new rules, and some reasons for
an exception no longer hold. For each linter (ruff, the type checker, rumdl,
dprint, shellcheck, arbitre, and eslint in alberta-hiking-resources):

1. List what is turned off, and how often each exception is used, in every
   project:

   ```bash
   grep -n -A30 '^\[tool.ruff.lint\]' */pyproject.toml
   grep -rn -E 'noqa|type: ignore|ty: ignore|iglootools: ignore' \
     --include='*.py' --include='*.md' --include='*.yml' */ | wc -l
   ```

2. For each rule turned off or ignored, check that its reason still holds, and
   remove the ones that do not.

3. Try what is not turned on yet, and count what it would report:

   ```bash
   uv run --no-sync ruff check --select ALL --statistics .
   ```

   Read the release notes of the year for new rules, in ruff especially, and
   turn on each one the projects pass or can pass with a small change.

4. Turn on the new strictness in common's shared configuration, or in the
   `lint-setup` rules that check each project's, release it, and adopt it
   everywhere. A project that cannot follow it yet records the exception, with
   what retires it.

## Retire the exceptions that no longer hold

Each exception in a project's `docs/guidelines.md` names what retires it, and
each ADR what would supersede it:

```bash
grep -rn -A1 'Retires when' */docs
grep -n '^## ADR-' */docs/architecture-decision-record.md
```

For each one, check the condition. Remove an exception that is met, and write
an ADR that supersedes a decision that no longer holds.

## Review the CLIs against open-source conventions

For each project that ships a command, read its options (the generated
`docs/cli-reference.md` of nbkp and photree, and each command's `--help` for
`iglootools`) against
[clig.dev](https://clig.dev/) and the
[GNU option conventions](https://www.gnu.org/prep/standards/html_node/Command_002dLine-Interfaces.html):

- the usual short and long names mean the usual thing: `-h/--help`,
  `--version`, `-n/--dry-run`, `-v/--verbose`, `-q/--quiet`, `-f/--force`,
  `-o/--output`;
- output for machines (`--json`) is on stdout, and messages are on stderr;
- exit codes are documented, and `NO_COLOR` is honoured;
- a destructive command asks, or needs `--force`, when run at a terminal.

nbkp and photree each keep CLI conventions in `docs/guidelines/cli.md`: what
both agree on is a `promote` candidate for common.

## Move the Python version

CPython ships a new minor release every October. Raise each project's
`requires-python` ceiling to allow it once its dependencies support it, and
raise the floor past any version at its end of life
([devguide.python.org/versions](https://devguide.python.org/versions/)).

## Check the credentials and the repository settings

- Rotate or renew every credential that expires: fine-grained tokens, the
  GitHub App keys behind the organization secrets, and anything the
  `## GitHub Config` sections name.
- Check every repository's shared settings with
  `uv run --no-sync iglootools workspace github-settings apply -n`, and apply
  the ones that drifted without `-n`. Then run the commands each project's
  `## GitHub Config` gives for its own settings.

## Rerun the tutorials

Follow nbkp's `docs/tutorial.md` end to end, as
[writing.md](../../guidelines/documentation/writing.md#follow-one-realistic-path-end-to-end)
asks, and fix the first step that no longer works.
