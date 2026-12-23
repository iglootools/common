# Writing Documents

How any document is written, by its kind: the rules every document follows, then
what makes an index, a tutorial, a how-to guide, a reference, an explanation or
a record good. Read it before writing a document or reworking one. Where each
document lives and what it is named is in [layout.md](layout.md); what a
particular document holds, such as the README or `domain.md`, is in its file
under `documents/`, listed in the [index](README.md).

<!-- toc -->
**On this page**

- [The kinds](#the-kinds)
- [Every kind](#every-kind)
  - [Write one kind per document](#write-one-kind-per-document)
  - [Open with who it is for and what it answers](#open-with-who-it-is-for-and-what-it-answers)
  - [Give each fact one home, and link to it](#give-each-fact-one-home-and-link-to-it)
  - [Write plainly, in short sentences and common words](#write-plainly-in-short-sentences-and-common-words)
  - [Use real examples](#use-real-examples)
- [Index](#index)
  - [Say when to go there, not what is inside](#say-when-to-go-there-not-what-is-inside)
  - [Start each link's description with its kind's verb](#start-each-links-description-with-its-kinds-verb)
- [Tutorial](#tutorial)
  - [Follow one realistic path, end to end](#follow-one-realistic-path-end-to-end)
- [How-to guide](#how-to-guide)
  - [Get a reader who knows the goal through one task](#get-a-reader-who-knows-the-goal-through-one-task)
- [Reference](#reference)
  - [Describe everything, the same way for each entry](#describe-everything-the-same-way-for-each-entry)
- [Explanation](#explanation)
  - [Answer one question, with the reasoning beside it](#answer-one-question-with-the-reasoning-beside-it)
- [Rules](#rules)
- [Record](#record)
  - [Keep what was decided or done, as it was at the time](#keep-what-was-decided-or-done-as-it-was-at-the-time)
<!-- tocstop -->

## The kinds

A document's kind is set by what its reader came to do:

| Kind | The reader wants to | In iglootools projects |
|---|---|---|
| [Index](#index) | find where something is | `README.md`, `CONTRIBUTING.md`, `AGENTS.md`, each `guidelines/*/README.md` |
| [Tutorial](#tutorial) | learn by doing, start to finish | nbkp's `tutorial.md` |
| [How-to guide](#how-to-guide) | follow the steps of a known task | `installation.md`, `usage.md`, `setup-development-environment.md`, `releasing-and-publishing.md`, network-infra's `operations.md` |
| [Reference](#reference) | look up an exact fact | `cli-reference.md`, `config-reference.md`, `features.md` |
| [Explanation](#explanation) | understand what something is and why it works that way | `domain.md`, `architecture.md`, `internals.md`, `philosophy.md` |
| [Rules](#rules) | know what a change must respect | the shared guidelines, `docs/guidelines.md` or `docs/guidelines/`, the testing strategy `docs/guidelines/testing.md`, a subsystem's `guidelines.md` |
| [Record](#record) | find out what was decided or done, and why | `architecture-decision-record.md`, `divergence-from-the-template.md`, network-infra's host log |

The first five are [Diátaxis](https://diataxis.fr/)'s four kinds plus the
indexes that link them; rules and records are what a codebase adds. Posts
written for an outside venue, such as nbkp's `marketing/`, follow the venue
rather than this file.

**Why:** each intent wants a different shape, and a document serving two serves
both badly. The full argument is in
[Write for one reader with one intent](../philosophy.md#write-for-one-reader-with-one-intent).

**Not checked:** it takes judgement: a document's kind is set by what its reader
came to do, which only a reading tells.

## Every kind

### Write one kind per document

Give each document one kind. A short section of another kind can stay. When it
grows, move it into a document of its own and link to it.

**Why:** a section of another kind grows unnoticed until the document has two
readers and serves neither. nbkp's `usage.md` grew an installation section,
which then duplicated `installation.md`.

**Not checked:** it takes judgement: when a section of another kind has grown
too long is a reading of the document.

### Open with who it is for and what it answers

The first sentence names the reader and the question. The next ones link to the
neighbouring documents for what this one leaves out.

**Why:** the reader learns in two lines whether they are in the right place,
rather than three screens in.

**Not checked:** it takes judgement: whether the first sentence names the reader
and the question is a reading of it.

### Give each fact one home, and link to it

Exhaustive lists live in the reference, the domain's concepts in `domain.md`,
and a rule in the one guideline at the level it applies to. Every other document
links there instead of restating it.

**Why:** a copy drifts, and nothing fails when it does. See
[State each fact once](../philosophy.md#state-each-fact-once).

**Not checked:** it takes judgement: a restated fact is usually a paraphrase,
which no text comparison recognizes.

- **Commands a reader follows are the exception**: setup and how-to steps, and
  an `AGENTS.md` command list, give them where the reader runs them, so a reader
  mid-task does not hop between pages.
- Link to a shared section instead only when it lists exactly the commands to
  run. When the project's commands take its own arguments, or differ, write
  them out in the project's document.
- The rule behind a command, and its reason, are still cited, not restated.

### Write plainly, in short sentences and common words

Write as you would explain the subject to a colleague: one idea per sentence,
the common word over the impressive one, and nothing a reader can skip. Cut
words that sound important and say nothing.

**Why:** a plain sentence is read once and understood. Inflated wording makes
the reader translate it, hides the one fact that matters among words that do
not, and reads as text nobody checked.

**Checked by:** `lint-docs` (`plain-words`).

- **Prefer the short, common word**: `use`, not `utilize` or `leverage`; `to`,
  not `in order to`; the reason it matters, not `crucial`, `pivotal` or
  `paramount`.
- **Drop the filler**: `it's worth noting that`, `a testament to`, `seamless`,
  `robust`, `comprehensive`, `delve`, `myriad`. Each claims a quality instead
  of showing it. Say what the thing does, or say nothing.
- **Say a thing once**, and do not sum up what was just said.
- **Prefer the active voice and a named actor**: "sync deletes the branch", not
  "the branch is deleted".
- **Use punctuation for structure, not effect**: a colon or a new sentence over
  a dash, no exclamation marks, and no bold for emphasis inside a sentence.
- This holds for every kind of text a project writes: documents, comments,
  commit messages, pull request descriptions and command output.
- The `plain-words` rule of `mise run lint-docs` reports these words outside
  code. Where one is the domain's own term, such as a `robust` estimator in
  statistics, silence it on its line with an `ignore=plain-words` comment that
  says so, as [layout.md](layout.md#check-the-documents-with-docs-lint)
  describes.

### Use real examples

Take each example from a working setup or command: short, copyable, and shown
with its real output. Keep an example of ten lines or fewer inline, where it
reads as part of the text. Link a longer one to the live file it comes from, or,
where none exists, to a template file beside the document.

**Why:** a real example has been run, so it is correct the day it is written,
and wrong in a way someone will notice later. A live file is checked and kept
current by the project that uses it, while a long copy in prose is checked by
nothing and costs every reader its length whether they need it or not.

**Not checked:** it takes judgement: whether an example came from a working
setup, with its real output, is not in the text.

## Index

### Say when to go there, not what is inside

An index lists where each thing is, one line per destination, saying when to go
there rather than what is inside. It fits on a screen, and holds no content of
its own. The README is the one exception: it also makes the case for the
project, which [documents/readme.md](documents/readme.md) spells out. An index
groups its links by the reader's journey, not by kind; which indexes a project
has is set by [layout.md](layout.md).

**Why:** everyone reads an index first, so every line in it costs every reader,
and any content it holds is a second copy of something else.

**Not checked:** it takes judgement: whether a line says when to go there, not
what is inside, is a reading of it.

### Start each link's description with its kind's verb

Each line says when to go there with the verb of the destination's kind, from
[the table](#the-kinds): *learn* for a tutorial, *follow* for a how-to guide,
*look up* for a reference, *understand* for an explanation,
*know what … must respect* for rules, *find out* for a record, and *find* for
another index. The
[`CONTRIBUTING.md` template](templates/CONTRIBUTING.md.template) shows it:

```markdown
- [docs/domain.md](docs/domain.md) — understand the domain concepts and how they relate
- [docs/config-reference.md](docs/config-reference.md) — look up every configuration field
```

**Why:** the reader learns what the document will do for them without knowing
the kinds' names, and the verb matches the document's own
[opening sentence](#open-with-who-it-is-for-and-what-it-answers).

**Not checked:** it takes judgement: the verb depends on the destination's kind,
which only a reading of that document tells.

## Tutorial

### Follow one realistic path, end to end

- **It does not branch.** Alternatives and options belong in the how-to guides,
  linked at the end.
- **Every step shows what the reader should see**, so a learner knows the step
  worked before moving on.
- **It explains just enough to continue**, and links to the explanation for the
  rest.
- **It is rerun end to end** whenever the commands it uses change.

**Why:** a learner cannot choose between alternatives yet, and a tutorial that
breaks at step seven loses them for good.

**Not checked:** it takes judgement, and rerunning the tutorial when its
commands change is a step no file records.

## How-to guide

### Get a reader who knows the goal through one task

- **Title each section by its task**: "Release a version", "Initializing a
  drive".
- **State the prerequisites first, then the steps as commands to copy, then how
  to check the result.**
- **Mark every step that writes or destroys**, and say how to recover from it,
  as network-infra's `operations.md` does with `# writes` and its ⚠️ callouts.
- **Record the dead ends.** For what does not work, give the command that would
  show it has changed: alberta-hiking-resources'
  [StackBlitz section](https://github.com/iglootools/alberta-hiking-resources/blob/main/docs/setup-development-environment.md#stackblitz-does-not-currently-work).

**Why:** the reader is mid-task and copying commands, so an ambiguous step costs
a mistake, not just time.

**Not checked:** it takes judgement: which steps write or destroy, and what a
reader needs first, is a reading of the task.

## Reference

### Describe everything, the same way for each entry

- **Complete, and generated from the code wherever it can be**, as
  [layout.md](layout.md#generate-references-from-the-code-and-check-them)
  describes.
- **One structure per entry**: name, type, default, allowed values, an example.
- **It describes, and does not instruct or argue.** It links to the how-to
  guides for tasks and to the explanation for reasons.

**Why:** a reader trusts a reference only while it is complete. One missing
option sends them to the code, and then for every option after that.

**Not checked:** it takes judgement: whether a hand-written reference is
complete, and only describes, is a reading of it against the code.

## Explanation

### Answer one question, with the reasoning beside it

An explanation answers one of three questions: *what* the project models
(`domain.md`); *which components and modules* its code is made of, and how they
relate (`architecture.md`); or *how* and *why* it behaves as it does
(`internals.md`). What each of the three holds, how it is laid out, and where
the line between them falls is in
[documents/domain-architecture-internals.md](documents/domain-architecture-internals.md).
Every explanation:

- **It uses the domain's vocabulary**, defined once in `domain.md`'s glossary.
- **It puts the reasoning next to what it explains**, as `Why …` subsections. A
  decision that spans components goes in the [record](#record) instead.
- **It draws a diagram where the structure matters more than the sequence.**

**Why:** the explanation is what keeps the next change consistent with the
design. Without it, every contributor re-derives the design from the code, and
some derive a different one.

**Not checked:** it takes judgement: which question a section answers, and where
a diagram helps, is a reading of it.

<!-- iglootools: ignore=rule-why it describes the kind of document, not a rule -->
## Rules

Rules say what a change must respect: the shared guidelines, a project's
`docs/guidelines.md`, its area conventions and its checklists. They are written
as [documents/guidelines.md](documents/guidelines.md) describes.

## Record

### Keep what was decided or done, as it was at the time

- **Append, never rewrite.** Add new entries at the end, dated. A changed
  decision is a new entry that supersedes the old one.
- **Each entry gives the context, the decision, the reason and the
  consequences**, and names what would retire it. The ADR format is in
  [documents/architecture-decision-record.md](documents/architecture-decision-record.md).
- **Log what was done, not what was meant**: a host log lists the commands as
  they were run.

**Why:** a record is worth keeping for what was believed when the decision was
made. An edited record turns into an explanation that has lost its history.

**Checked by:** `lint-docs`.

**Not checked:** the checks cover only `docs/architecture-decision-record.md`;
other records, and whether a log lists what was done, take a reading.
