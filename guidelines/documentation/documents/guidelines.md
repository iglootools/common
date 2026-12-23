# Writing Guidelines

How to write a rule: in the shared guidelines, and in a project's guidelines
files at the paths
[layout.md](../layout.md#keep-the-projects-guidelines-at-conventional-paths)
names, including what a project's entry file holds. Read it before adding or
reworking a rule, or writing a project's `docs/guidelines.md`. Rules are one of
the [kinds of document](../writing.md), so the rules for
[every kind](../writing.md#every-kind) apply too. `philosophy.md` is an
[explanation](../writing.md#explanation), and these rules do not apply to it.

<!-- toc -->
**On this page**

- [Shape](#shape)
  - [Name the files or changes the guideline governs in its opening](#name-the-files-or-changes-the-guideline-governs-in-its-opening)
  - [Head each rule with the rule itself](#head-each-rule-with-the-rule-itself)
  - [Write one idea per sentence](#write-one-idea-per-sentence)
- [Reasons](#reasons)
  - [State the rule, then why, then the details](#state-the-rule-then-why-then-the-details)
  - [Say how firmly a rule holds](#say-how-firmly-a-rule-holds)
  - [Move a long why out of the rule](#move-a-long-why-out-of-the-rule)
- [Placement](#placement)
  - [Place each rule at the level of modularity it applies to](#place-each-rule-at-the-level-of-modularity-it-applies-to)
  - [State each rule once, and cite it everywhere else](#state-each-rule-once-and-cite-it-everywhere-else)
  - [Let a check hold what a check can enforce](#let-a-check-hold-what-a-check-can-enforce)
  - [Say which check enforces the rule, or why none does](#say-which-check-enforces-the-rule-or-why-none-does)
  - [Register a new or renamed guideline in its directory's index](#register-a-new-or-renamed-guideline-in-its-directorys-index)
  - [Keep the always-on files to what every change needs](#keep-the-always-on-files-to-what-every-change-needs)
  - [Leave out what is not a rule](#leave-out-what-is-not-a-rule)
- [A project's entry file](#a-projects-entry-file)
  - [Hold the entry file to rules and links, in the template's order](#hold-the-entry-file-to-rules-and-links-in-the-templates-order)
<!-- tocstop -->

## Shape

### Name the files or changes the guideline governs in its opening

For a guideline,
[Open with who it is for and what it answers](../writing.md#open-with-who-it-is-for-and-what-it-answers)
means that the first paragraph names the files or changes it governs and the
moment to read it. The table of contents follows.

**Why:** a person or an agent deciding whether the guideline applies to their
change reads that paragraph first, after the index row that sent them there. A
vague one sends them past a guideline they needed, or into one they did not.

**Not checked:** it takes judgement: whether the first paragraph names the files
and the moment to read it is a reading of it.

### Head each rule with the rule itself

Each `###` heading is the rule, stated in the imperative: "Name tasks by
family", not "Task naming".

**Why:** the table of contents becomes the full list of rules, readable without
opening a section, and a link to the rule tells the reader what the rule says.

**Not checked:** it takes judgement: whether a heading states the rule, in the
imperative, is a reading of it.

### Write one idea per sentence

Use bullets for parallel cases and tables for mappings.

**Why:** a sentence carrying two ideas hides the second, and a list of cases in
prose cannot be scanned.

**Not checked:** it takes judgement: whether a sentence holds one idea is a
reading of it.

## Reasons

### State the rule, then why, then the details

Each rule follows the same shape:

```markdown
### Pin every action to a commit SHA

One to three sentences stating the rule precisely enough to follow it.

**Why:** what breaks, or what is lost, when it is not followed, in one or two
sentences. [Rationale](#pin-every-action-to-a-commit-sha-1) when it needs more.

**Checked by:** `lint-github-actions`.

- The specifics: the cases, the commands, the exceptions already known.
```

**Why:** a reader who wants only what to do reads the statement and the details.
One who is weighing an exception reads the labelled line. Neither has to dig the
other out of a paragraph. Why every rule carries a reason at all is in
[A rule carries its reason](../../philosophy.md#a-rule-carries-its-reason).

**Checked by:** `lint-docs` (`rule-why`).

**Not checked:** it takes judgement whether the statement comes first and the
details last; `rule-why` checks only that the `**Why:**` is there.

### Say how firmly a rule holds

Every shared rule is a default, departed from as
[Documented Exceptions](../../applying-the-guidelines.md#documented-exceptions)
describes. Do not repeat that in each file. The **Why:** line already calibrates
the rule. Where breaking it is never acceptable, for instance because the
failure is silent or a security risk, say so. Where an exception is already
known, list it with the rule.

**Why:** a reason that names a silent failure reads as firm, and one that names
consistency reads as negotiable. A reader can only weigh an exception against a
reason they can see, as
[A rule carries its reason](../../philosophy.md#a-rule-carries-its-reason)
argues.

**Not checked:** it takes judgement: how firm a reason reads, and whether a
known exception is missing, is a reading of the rule.

### Move a long why out of the rule

When the reason needs more than two sentences, give it a `###` of the same name
under a `## Rationale` section at the end of the file, and link to it from the
rule's **Why:** line. Reasoning that more than one guideline rests on goes in
[philosophy.md](../../philosophy.md) instead, and each guideline links to it.

**Why:** the rules stay compact enough to scan, and the argument is still one
click away for the reader who needs it.

**Not checked:** a check is not written yet: it would count the sentences of
each `**Why:**` and ask for a `## Rationale` link past two.

## Placement

### Place each rule at the level of modularity it applies to

Guidelines exist at three levels, from the widest to the narrowest:

| Level | Where | Applies to |
|---|---|---|
| Common | the shared guidelines in iglootools/common | every project |
| Repository | the project's `docs/guidelines.md`, or its `docs/guidelines/` directory | every file of one project |
| Module | `<dir>/guidelines.md`, or a `<dir>/guidelines/` directory | every file under `<dir>` |

State a rule at the widest level where it holds for everything below it, and no
wider. A rule that holds for one module goes in that module's guidelines; one
that every project follows goes in common.

**Why:** a rule placed too wide is broken by everything it does not fit, and
gets departed from until it means nothing. A rule placed too narrow is copied
from module to module and from project to project, and the copies drift. The
level also decides who reads it: common's indexes reach every session, a
module's file only the changes under it.

**Not checked:** it takes judgement: how widely a rule holds is a reading of the
code and the projects it governs.

- **Move a rule up when the levels below repeat it**: two modules with the same
  rule share it at the repository level, and two projects at common, as
  [workflow.md › Add to common before removing the projects' copies](../../coding/workflow.md#add-to-common-before-removing-the-projects-copies)
  describes. The consistency audit reports such a rule as `PROMOTE`.
- **Move a rule down when only one part follows it**, rather than listing
  exceptions for every other part.
- **A narrower level departs from a wider one only in writing**, as
  [applying-the-guidelines.md › Precedence](../../applying-the-guidelines.md#precedence)
  describes.

### State each rule once, and cite it everywhere else

This is
[Give each fact one home](../writing.md#give-each-fact-one-home-and-link-to-it)
applied to rules. Within its level, state a rule in the one guideline whose
trigger covers it. Any other guideline that touches the subject cites it in one
line, linking to the section: "Name the task as
[mise.md › Name tasks by family](../../project-setup/mise.md#name-tasks-by-family)
describes." Do not summarize it. If the other file's readers need the rule in
front of them, route them to both files from the directory's index rather than
copying the rule.

**Why:** a summary is a copy, and copies drift without anything failing. The
reader cannot tell which version wins.

**Not checked:** it takes judgement: a restated rule is usually a paraphrase,
which no text comparison recognizes.

### Let a check hold what a check can enforce

When a tool, a test or a `lint-*` task enforces a rule, the guideline states the
rule, names the check and the task that fixes it, and stops. The check's
configuration is the specification. When nothing enforces it yet, look for a way
to add a check before settling for prose: one of the tools
[general.md › Enforce with a tool what a tool can check](../../coding/general.md#enforce-with-a-tool-what-a-tool-can-check)
names, a `lint-*` task, or a small `iglootools` command such as
`repo lint-common-pins`.

**Why:** prose that spells out what a check enforces is a second copy of the
check. When the check changes, the prose quietly goes wrong. A rule held only in
prose is applied unevenly and drifts without anything failing, while a check
corrects every contributor on every change, as
[Invest in the harness](../../philosophy.md#invest-in-the-harness-not-in-the-instructions)
argues.

**Checked by:** `lint-rule-tables`.

- When a check is out of reach (it would need judgement, or cost more than the
  mistakes it catches), keep the rule in prose.
- An `iglootools` check with a code per rule (`lint-setup`, `lint-commits`,
  `docs lint`, `github-workflows lint`, `python lint`) declares, beside its
  codes, the sections each code enforces. The table of its rules in the
  guideline is generated from them by `mise run rule-tables`, and
  `lint-rule-tables` fails until it is regenerated.

### Say which check enforces the rule, or why none does

After the rule's **Why:**, a `**Checked by:**` paragraph names the checks that
enforce it, each by the task that runs it, with the codes of its findings where
it has them. A rule no check enforces has a `**Not checked:**` paragraph
instead, saying why in a sentence: it takes judgement, it is a step of a process
no file records, it is about something outside the repository, or the check is
not written yet. A rule a check enforces only in part has both, the second
saying what the check leaves out. `docs lint` fails on a rule with neither
(`rule-checked`).

**Why:** a reader cannot tell a rule a check holds from one only reviewers hold,
so the second is broken unnoticed while the first is trusted to catch what it
does not. Naming the check, or the reason there is none, shows which rules need
a reviewer's eye, and which are a check waiting to be written.

**Checked by:** `lint-checked-by`, `lint-docs` (`rule-checked`).

- In common, the checks are the source: each declares the sections it enforces
  (`CHECK_RULES`, and the rows of each check with a code per rule), and
  `mise run checked-by` writes the `**Checked by:**` paragraphs from them, which
  `lint-checked-by` holds. Add a rule a check enforces to the check's
  declaration, not to the paragraph.
- In a project, the rules in the guidelines files at the paths
  [layout.md](../layout.md#keep-the-projects-guidelines-at-conventional-paths)
  names carry the paragraphs too, written by hand, each check named by its mise
  task (`iglootools repo checks` lists them).
- The reason a rule is not checked is one sentence, not a second statement of
  the rule. "It takes judgement" is enough when that is the whole of it.

### Register a new or renamed guideline in its directory's index

Give every file under `guidelines/`, templates included, one line in its
directory's `README.md`, written as
[indexes](../writing.md#say-when-to-go-there-not-what-is-inside) are: every
change that should send a reader there, precisely enough to recognize the change
by the files it touches. A new directory, or a file at the top of `guidelines/`,
also gets a line in `guidelines/README.md`. Update the line when the file is
renamed or its trigger changes. `mise run lint-guideline-indexes`
(`iglootools common check-indexes`) fails on a file missing from its index.

**Why:** the indexes are the only route to a guideline: people find the files
through them, and the plugin puts them, and nothing else of the shared
guidelines, in every agent session. A file left out exists without ever being
read, and a vague trigger is one nobody recognizes.

**Checked by:** `lint-guideline-indexes`.

### Keep the always-on files to what every change needs

The shared indexes (`guidelines/README.md` and every directory's `README.md`)
and each project's guidelines entry file (`docs/guidelines.md`, or
`docs/guidelines/README.md`) go into every agent session. An index holds a line
per file and nothing else. A rule in the entry file must apply to every change
in its scope: a rule about particular files belongs in the guideline those files
trigger, and anything long moves to a file of its own, linked from the entry
file.

**Why:** a line in an always-on file is read in every session, by readers who do
not need it.

**Not checked:** it takes judgement: whether a line applies to every change in
its scope is a reading of it.

### Leave out what is not a rule

- **No history.** What changed, and when, belongs in the commit. When a reader
  needs the history to understand a rule (what was tried, what broke, what was
  decided against), record it as an entry in the
  [architecture decision record](architecture-decision-record.md)
  and link it from the rule's **Why:** line. Keep a line about the old way in
  the guideline itself only when it prevents a return to it, and then write it
  as the reason.
- **No hedging, and no addressing an agent.** Write the rule for a person
  ([Documentation for people first](../../philosophy.md#documentation-for-people-first-agent-configuration-for-the-gaps)).
  Which file an agent reads, and when, is for the indexes and the hooks
  to decide.
- **Move what is not a rule to where it belongs**: an argument to the
  `## Rationale` section or `philosophy.md`, a procedure or a reference to the
  project's `docs/`, and a description of how a tool works to its code.

**Why:** length hides the rule. The always-on guidelines are paid for in every
session, and the others each time they are read.

**Not checked:** it takes judgement: history, hedging and arguments are told
apart from rules only by reading them.

## A project's entry file

### Hold the entry file to rules and links, in the template's order

A project's entry file (`docs/guidelines.md`, or `docs/guidelines/README.md`)
holds what departs from the shared guidelines, which shared sections are out of
scope, the project's own rules, and a link to everything else. Start it from
[templates/guidelines.md.template](../templates/guidelines.md.template), written
for nbkp's `docs/guidelines/README.md`.

**Why:** it is loaded into every agent session, after the shared guidelines'
indexes, and overrides them as
[applying-the-guidelines.md › Precedence](../../applying-the-guidelines.md#precedence)
describes, so it holds only what every change needs, as
[Keep the always-on files to what every change needs](#keep-the-always-on-files-to-what-every-change-needs)
asks. The other guidelines files are read when a change reaches what they
govern.

**Checked by:** `lint-docs` (`template-sections`).

- **Its sections, in this order and each only when it has content**:
  `## Area conventions`, `## Out of scope`, `## Exceptions`, `## Rules` and
  `## Documentation` (the
  [checklist](../layout.md#name-which-document-each-kind-of-change-updates)).
- **The tests' rules and the patch table are in `docs/guidelines/testing.md`**,
  indexed under `## Area conventions`, as [testing.md](testing.md) describes.
- **Each exception** is a `###` heading stating what the project does, then
  `Overrides [<file> › <heading>](<link>): <what the project does instead>.`, a
  `**Why:**` line and a `**Retires when:**` line, or `**Never retires:**` with
  the reason it cannot.
