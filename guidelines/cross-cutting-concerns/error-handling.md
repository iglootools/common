# Error Handling

How code reports a failure and handles one, in any language: whether an error
is raised or returned, how specific it is, and what it carries. Read it before
writing code that can fail, catches an error or reports one. The Python form of
these rules is in [python.md › Errors](../coding/python.md#errors), and how a
command reports an error to its user in
[cli.md](../coding/cli.md#report-errors-and-choose-the-exit-code-only-at-the-cli-edge).

<!-- toc -->
**On this page**

- [Surface every error; never swallow one](#surface-every-error-never-swallow-one)
- [Return the errors a caller is expected to handle, and raise the rest](#return-the-errors-a-caller-is-expected-to-handle-and-raise-the-rest)
- [Raise or return the most specific error that describes the condition](#raise-or-return-the-most-specific-error-that-describes-the-condition)
- [Give an error every diagnostic needed to handle and report it](#give-an-error-every-diagnostic-needed-to-handle-and-report-it)
- [Treat a file that exists but cannot be read as an error, never as absent](#treat-a-file-that-exists-but-cannot-be-read-as-an-error-never-as-absent)
<!-- tocstop -->

## Surface every error; never swallow one

Validate inputs and configuration early, and let every failure reach someone
who sees it. Catch an error only to handle it with a defined outcome, to
translate it into a more specific one, or to report it at the
[edge](../coding/cli.md#report-errors-and-choose-the-exit-code-only-at-the-cli-edge).

**Why:** a silent failure surfaces later, far from its cause. See
[Errors as first-class values](../philosophy.md#errors-as-first-class-values).

**Checked by:** `lint-ruff`.

**Not checked:** it takes judgement whether a caught error is handled with a
defined outcome; ruff sees only a bare, blind or silently passed `except`.

- Catching an error and carrying on with a default, an empty result or only a
  log line swallows it, unless that default is the documented outcome for the
  case, such as a missing optional file.
- Catch the narrowest error the handling applies to, never every error.

## Return the errors a caller is expected to handle, and raise the rest

What a failure is decides how it leaves a function:

| Failure | Example | Leaves the function |
|---|---|---|
| A domain error: an expected outcome the caller handles | the album does not exist, the volume is locked, the configuration is invalid | returned as a value (`Either` in Scala, `Result` in Rust) where the language has an idiom for one, raised otherwise |
| A broken invariant or inconsistent state: a bug to fix, not to handle | an impossible enum value, an index that disagrees with its files | raised |
| A failed I/O or network operation | a timeout, a refused connection, a full disk | raised |

**Why:** a returned error is in the signature, so the type checker makes the
caller handle it. A bug halts rather than being handled. The caller of a
failed I/O operation can only retry or give up.

**Not checked:** it takes judgement: whether a failure is one the caller is
expected to handle.

- Where the protocol tells the caller what to do, such as an HTTP 404 meaning
  not found or a `Retry-After`, the I/O layer turns the failure into a domain
  error.
- Python raises all three:
  [python.md › Raise every error](../coding/python.md#raise-every-error-and-handle-every-kind-a-caller-catches).

## Raise or return the most specific error that describes the condition

Give each condition that a caller or a user tells apart an error of its own.
Never use a generic one, such as a bare `Exception`, a string, or one HTTP
status for every failure.

**Why:** a caller handles only what it can tell apart, and a generic error makes
it parse the message. See
[Task-driven interfaces](../philosophy.md#task-driven-interfaces-not-crud).

**Checked by:** `lint-ruff`.

**Not checked:** beyond a bare `Exception`, it takes judgement whether two
conditions need errors of their own.

## Give an error every diagnostic needed to handle and report it

An error carries, as fields: what failed, the inputs and identifiers it failed
on (the path, the volume, the command with its exit status and stderr), the
underlying cause, and how to fix it where that is known. An error that wraps
another keeps the original as its cause.

**Why:** the code that handles the error, the message the user reads and the
person debugging it have only what the error carries. A dropped cause turns a
precise failure into a guess.

**Checked by:** `lint-ruff`.

**Not checked:** it takes judgement whether an error carries every field needed
to handle and report it; ruff sees only a dropped cause.

- The fields are data, worded at the edge
  ([Return data from the core](../coding/general.md#return-data-from-the-core-and-render-it-at-the-edge)).
- The Python form of keeping the cause is
  [python.md › Chain the exceptions you translate](../coding/python.md#catch-only-the-exceptions-you-handle-and-chain-the-ones-you-translate).

## Treat a file that exists but cannot be read as an error, never as absent

Report a file as missing only when it does not exist. One that exists but is
empty, truncated or invalid raises an error that says so.

**Why:** code that treats a corrupt file as absent recreates it with fresh
values, silently orphaning whatever referred to the old ones, as photree learned
when a truncated `album.yaml` lost its album ID.

**Not checked:** it takes judgement: whether code that reads a file tells a
missing one from an unreadable one.
