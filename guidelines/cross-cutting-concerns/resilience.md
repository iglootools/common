# Resilience

How code survives a failure partway through, in any language. Read it before
writing code that calls over a network, changes the state of another system and
then reads it, offers others an operation that changes state, changes data in
more than one step, or changes many items in one run.

<!-- toc -->
**On this page**

- [Bound every network operation with a timeout, and retry only where the context calls for it](#bound-every-network-operation-with-a-timeout-and-retry-only-where-the-context-calls-for-it)
- [Don't trust a read right after a write, unless the system documents read-your-writes consistency](#dont-trust-a-read-right-after-a-write-unless-the-system-documents-read-your-writes-consistency)
- [State when a write becomes visible to reads, and let the caller check that it has](#state-when-a-write-becomes-visible-to-reads-and-let-the-caller-check-that-it-has)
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

## Don't trust a read right after a write, unless the system documents read-your-writes consistency

After changing the state of another system, read it again until the expected
state shows, within a limit. The exception is a system that documents
read-your-writes consistency (also called read-after-write, and implied by
strong consistency or linearizability): once a write has returned, a later read
by the same client sees it. When the documentation is silent, assume it does not
hold.

This is the consumer's side. What a service owes its own callers is
[the next rule](#state-when-a-write-becomes-visible-to-reads-and-let-the-caller-check-that-it-has).

**Why:** many systems are eventually consistent and never say so in their
contract: a cloud API, a DNS zone, a search index, but also the device manager
of one machine, which hears of a change after the command that made it returned.
The first reading then shows the old state, most often under load, so the code
passes its tests and fails in use. See
[Assume failure in distributed systems](../philosophy.md#assume-failure-in-distributed-systems).

**Not checked:** judgement.

- **Only the system's own documentation counts**, whatever words it uses, and it
  has to cover the way the code reads: a command can have finished its work
  while another tool still lists the old state. That it always worked, an exit
  code of 0 and a passing test promise nothing.
- **Don't take a transaction isolation level for it**: "serializable" orders
  concurrent transactions, and by itself does not say that a read, from a
  replica for example, sees the latest commit.
- **Leave a trace of the promise**: where code relies on the first reading, a
  comment links to the documentation it relies on. What everybody knows, such as
  that a file just written can be read back, needs none.
- **Use the system's own way to wait first**, such as `udevadm settle` or
  `kubectl wait`, then read the state.
- **Repeat the reading, not the change.** Make the change again only if it is
  idempotent, and starting from a fresh reading.
- **Ask for more proof that something is gone than that it is there**: "not
  listed" can also mean "not listed yet". Read it as gone several times in a
  row, or find a positive sign of it.
- **Wait only when there is a reason to expect the state**, such as a change the
  code just made. Something absent for another reason, such as an unplugged
  drive, is reported at once.
- **When the limit is reached, fail, and say what was read last.** Never go on
  as if the change had shown.

## State when a write becomes visible to reads, and let the caller check that it has

For every operation you offer that changes state, whether through an API, a
library or a command line, document when a later read shows the change. Where it
is not as soon as the operation returns, return something the caller can use to
find out whether the operation was carried out, and whether the side it reads
from has caught up.

**Why:** a caller that is told nothing has to guess. It polls for a state that
may never come, because the write was rejected or another one replaced it, or it
sleeps for a while and fails under load. Only the provider knows how far its
read side has come. Be lenient about what other systems leave unsaid, and
explicit about your own. See
[Assume failure in distributed systems](../philosophy.md#assume-failure-in-distributed-systems).

**Not checked:** judgement.

- **Offer read-your-writes consistency where it costs little**, as one process
  over one database does. Documenting it is then enough, and no caller needs a
  way to wait.
- **State the guarantee for each way of reading**: a lookup by key can show a
  change at once while a search, a list, a cache or a replica shows it later.
- **Identify each write with a request ID**, and let the caller look up what
  became of it: pending, done, or failed and why. An operation that was only
  accepted says so, as HTTP does with 202, and never reports success. An ID that
  the caller chooses also makes a retry safe, because the service recognizes the
  repeated request.
- **Let the caller compare the read side with its write.** With an event log,
  the write returns its offset, and each read says up to which offset its view
  has come, or takes an offset to wait for. Without one, a version of the
  resource, a consistency token or a status that covers the views does the same.
- **Don't confuse the two**: that a request is done does not say that a view fed
  from it later shows the change. Say which of them a "done" covers.
- **Offer the wait itself**, such as a `--wait` option or a call that returns
  once the change shows, with a timeout. Reaching the timeout is reported as
  "not visible yet", not as a failed write.
- **Say how long an ID or an offset can be looked up**, and answer an expired
  one differently from one that never existed.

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
