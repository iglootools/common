# Resilience

How code survives a failure partway through, in any language. Read it before
writing code that calls over a network, changes data in more than one step, or
changes many items in one run.

<!-- toc -->
**On this page**

- [Bound every network operation with a timeout, and retry only where the context calls for it](#bound-every-network-operation-with-a-timeout-and-retry-only-where-the-context-calls-for-it)
- [Make operations idempotent, and recoverable when one fails partway](#make-operations-idempotent-and-recoverable-when-one-fails-partway)
<!-- tocstop -->

## Bound every network operation with a timeout, and retry only where the context calls for it

Give every call that leaves the process over a network a timeout: an HTTP
request, a database query, a command run over SSH. Retry a failed call only
where a retry is both safe and useful in that context.

**Why:** a call without a timeout hangs for as long as the other side does. A
blind retry repeats a change that was not idempotent, or adds load to a service
that is already failing. See
[Assume failure in distributed systems](../philosophy.md#assume-failure-in-distributed-systems).

**Checked by:** `lint-python`.

- Retry only a transient failure, such as a timeout, a refused connection, a 429
  or a 503, and only for an idempotent operation.
- Bound the retries in count or in total time, and back off between them, with
  jitter.
- Retry in one layer only, because retries at every layer multiply.
- An interactive command may instead report the failure at once and let the
  user run it again.

## Make operations idempotent, and recoverable when one fails partway

Write an operation so that running it twice, or again after it failed, gives the
result of running it once. Where a failure can leave the work half done, record
what the operation set out to do before its first change, so that it can be
carried to completion afterwards, or rolled back cleanly.

**Why:** a failure partway through is the normal case. An idempotent operation
recovers by running again, but only when something still knows what was asked:
without a record of the intent, half-done work looks like finished work, and the
next operation builds on it. See
[Event-driven, append-only, replayable](../philosophy.md#event-driven-append-only-replayable).

**Not checked:** judgement.

- **Batches, long-running operations and transactions over several resources
  need the most care**: the longer the work and the more it touches, the
  likelier it stops in the middle.
- **Many mechanisms fit, depending on the context**: an atomic replacement, a
  database transaction, a journal, a command log, a saga, an event-sourced
  design. Choose the simplest one that meets the project's needs.
  [philosophy.md](../philosophy.md#event-driven-append-only-replayable)
  gives the general approach for an application that is complex enough, or
  distributed.
- **Document the mechanism the project chose** in its `docs/internals.md` or
  `docs/architecture.md`, and the rules for using it in the project's own
  guidelines.
