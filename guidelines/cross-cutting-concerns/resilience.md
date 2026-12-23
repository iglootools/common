# Resilience

How code survives a failure partway through, in any language: a network call
that hangs or fails, an operation interrupted midway, a batch left half done.
Read it before writing code that calls over a network, changes data in more
than one step, or changes many items in one run.

<!-- toc -->
**On this page**

- [Bound every network operation with a timeout, and retry only where the context calls for it](#bound-every-network-operation-with-a-timeout-and-retry-only-where-the-context-calls-for-it)
- [Make operations idempotent, and leave state consistent when one fails partway](#make-operations-idempotent-and-leave-state-consistent-when-one-fails-partway)
- [Mark a batch in progress, and offer the command that recovers it](#mark-a-batch-in-progress-and-offer-the-command-that-recovers-it)
<!-- tocstop -->

## Bound every network operation with a timeout, and retry only where the context calls for it

Give every call that leaves the process over a network a timeout: an HTTP
request, a database query, a command run over SSH. Retry a failed call only
where a retry is both safe and useful in that context.

**Why:** a call without a timeout hangs for as long as the other side does. A
blind retry repeats a change that was not idempotent, or adds load to a service
that is already failing. See
[Assume failure in distributed systems](../philosophy.md#assume-failure-in-distributed-systems).

**Checked by:** `lint-python` (`network-timeout`).

- Retry only a transient failure, such as a timeout, a refused connection, a 429
  or a 503, and only for an idempotent operation.
- Bound the retries in count or in total time, and back off between them, with
  jitter.
- Retry in one layer only, because retries at every layer multiply.
- An interactive command may instead report the failure at once and let the
  user run it again.

## Make operations idempotent, and leave state consistent when one fails partway

Write an operation so that running it twice, or again after it failed, gives the
result of running it once. Order its steps so that a failure at any point leaves
state consistent, or in a state that the next run brings back to consistent.

**Why:** a failure partway through is the normal case, and an idempotent
operation recovers by running again, with no cleanup by hand. See
[Make processing idempotent](../philosophy.md#event-driven-append-only-replayable).

**Not checked:** it takes judgement: whether every step can run twice, and what
a failure partway leaves behind.

- Replace a file by writing a temporary file in the same directory and renaming
  it over the original, never by rewriting it in place.
- Create what is referred to before what refers to it, and delete in the
  reverse order.
- Where a step cannot be made idempotent, record that it ran before moving on,
  and check the record on the next run.

## Mark a batch in progress, and offer the command that recovers it

Before a batch makes its first change, write a marker recording its plan, and
remove the marker only once every change is in place. While a marker exists,
every command that would take the half-done state for real refuses and names
the command that recovers it, which completes the batch or reverts it.

**Why:** a batch can still fail partway (a full disk, Ctrl-C, a crash) after
[every check passed](../coding/cli.md#check-every-item-of-a-batch-before-changing-any).
Without a marker, the next command cannot tell a half-done batch from a finished
one, and acts on missing files as if the user had deleted them.

**Not checked:** it takes judgement: which operations are batches, and whether
the marker holds enough to recover one.

- **The marker holds the plan**: the operation, its inputs and its steps, as
  the core [decided them](../coding/general.md#decide-a-plan-then-carry-it-out).
  Recovery needs the plan to finish or undo the work. An empty file would only
  block.
- **It lives in the tool's own metadata directory**, such as photree's
  `.photree/`, never among the user's files, and is written to a temporary file
  renamed into place
  ([above](#make-operations-idempotent-and-leave-state-consistent-when-one-fails-partway)),
  so an interruption never leaves half a marker.
- **Recovery completes the batch by default**, since that is what the user
  asked for. It reverts instead when completing cannot work, such as when an
  input is gone, or when the user asks it to with an option. It has `--dry-run`,
  and an interrupted recovery runs again from the same marker.
- **A batch that is idempotent** recovers by running again: the recovery
  command can be the batch itself, and the marker still blocks the other
  commands until it finishes.
- **The refusal holds even with `--force`**: the files missing from a half-done
  batch were never written, not deleted, and forcing a command through would
  act on that difference.
- **The check command lists unfinished batches**
  ([cli.md](../coding/cli.md#provide-preflight-checks-and-troubleshooting-commands)).
- photree does part of this: `album refresh` marks a directory incomplete in
  `.photree/incomplete/` until every file is in place, and `album fix
  --rm-upstream` refuses a marked one, even with `--force`. Its marks record
  only which directory is incomplete, enough because a refresh rebuilds it
  from scratch.
