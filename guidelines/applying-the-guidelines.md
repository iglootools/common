# Applying the Guidelines

How the shared guidelines apply to an iglootools project: which rule wins when a
project has its own, how a project departs from one, and how a change is checked
against them before it is called done. It covers every guideline and
[philosophy.md](philosophy.md), not only the coding rules.

<!-- toc -->
**On this page**

- [Precedence](#precedence)
  - [The most specific documented rule wins](#the-most-specific-documented-rule-wins)
- [Checking the Change](#checking-the-change)
  - [Walk the diff against every guideline it reached before calling it done](#walk-the-diff-against-every-guideline-it-reached-before-calling-it-done)
- [Documented Exceptions](#documented-exceptions)
  - [Write each departure, and its reason, where a reader will hit it](#write-each-departure-and-its-reason-where-a-reader-will-hit-it)
  - [Name the condition that retires it](#name-the-condition-that-retires-it)
<!-- tocstop -->

## Precedence

### The most specific documented rule wins

A subsystem's guidelines (`<dir>/guidelines.md`, `<dir>/guidelines/`) override
the project's for every file under `<dir>`; the project's (`docs/guidelines.md`
and what it links) override the shared guidelines; the shared guidelines apply
[philosophy.md](philosophy.md). Where no more specific rule is written down, the
shared one stands. Where the guidelines live is
[layout.md](documentation/layout.md#keep-the-projects-guidelines-at-conventional-paths)'s,
and what goes in them
[documents/guidelines.md](documentation/documents/guidelines.md)'s.

**Why:** the narrower the level, the closer its rule is to the constraints of
the code it governs, so a module's written rule beats the project's, and the
project's beats common's. Written down, it can be reviewed, where a divergence
only in the code cannot be told from a mistake. Which level a rule belongs to
is decided as
[documents/guidelines.md](documentation/documents/guidelines.md#place-each-rule-at-the-level-of-modularity-it-applies-to)
describes.

**Not checked:** it takes judgement: which written rule governs a change, and
whether a divergence was ever written down, is read when the change is made.

- **Check before departing:** the project's guidelines entry file; any
  guidelines file that governs what you are editing; and any comment at the
  point of departure in the file itself.
- **Undocumented divergence is drift, not an override:** do not carry it into
  the change. Follow the shared rule, and say what you found.

## Checking the Change

### Walk the diff against every guideline it reached before calling it done

Check the change against the text of each guideline it reached, rule by rule,
rather than trusting that they were applied while writing, and say what the
check changed.

**Why:** a rule applied from memory is the one that slips, and most of these
rules guard against failures nothing reports, so a reviewer is the next chance
to catch it.

**Not checked:** it is a step of finishing a change, which no file records.

1. The checklists in the project's guidelines that cover this kind of change,
   including any its entry file links to.
2. [coding/general.md](coding/general.md), then
   [coding/python.md](coding/python.md) for a Python change, against what the
   diff actually does.
3. Every other guideline the change reached, as the
   [indexes](README.md) route it.
4. [coding/git.md](coding/git.md), against the branch's commits, not only its
   diff.

## Documented Exceptions

### Write each departure, and its reason, where a reader will hit it

A project or module may depart from any shared guideline or
[philosophy.md](philosophy.md) principle, or add rules of its own, when it
writes the departure down with a reason a reviewer would accept, naming the rule
it overrides: "we ignore this rule because X, and do Y instead".

**Why:** a documented divergence is a decision; an undocumented one is drift.

**Checked by:** `lint-docs` (`exception-shape`).

- **Project-wide**: in the project's `docs/guidelines.md`, against the rule it
  overrides, extending any entry already there on the same subject.
- **Local or config-level**: a comment at the point of departure, such as a
  `[tool.ruff.lint] ignore` entry with its decision, a `# noqa` with its reason,
  or a comment above a constraint in `pyproject.toml`.
- Legitimate reasons: a performance constraint, an ecosystem convention, a
  third-party limitation, a platform or version still supported.
- "We have not gotten around to it" is debt, not an exception: do the work, or
  record it wherever the project tracks debt.

### Name the condition that retires it

Every exception names the event that would retire it: "revisit when X supports
Y", "drop this once we no longer support Z". One that can never retire says why,
such as a constraint of the platform that will not change. The shape to copy is
[When a dependency lags](project-setup/python-tooling.md#when-a-dependency-lags):
next to the setting it overrides, naming the dependency that forces it and the
event that retires it.

**Why:** without one it becomes permanent once nobody remembers why.

**Checked by:** `lint-docs` (`exception-shape`).
