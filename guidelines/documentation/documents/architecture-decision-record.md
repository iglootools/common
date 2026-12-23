# Architecture Decision Record

What goes in a project's `docs/architecture-decision-record.md`, and the shape
of each entry. Read it before recording a decision, or superseding one. The log
is a [record](../writing.md#record), so the rules for records apply too.

## Record architectural decisions in an append-only log

A decision that affects more than one component, and that someone would
otherwise argue about again
([Document the why, not the what](../../philosophy.md#document-the-why-not-the-what)),
goes in `docs/architecture-decision-record.md`: one file, newest entry at the
bottom, each numbered and titled with the decision itself:

```markdown
## ADR-004 — Let retired URLs 404 rather than ship meta-refresh stubs

**Date:** when the decision was taken (plus **Recorded:**, if it was written up later)
**Status:** Accepted (or: Accepted — supersedes ADR-00N)

### Context
### Decision
### Rationale
### Consequences
```

**Why:** without the reasoning on record, the next person to question the choice
reargues it from scratch, or reverses it without knowing what it was protecting.

**Checked by:** `lint-docs` (`adr-shape`, `adr-append-only`).

- **Write it as a [record](../writing.md#record)**: append, supersede rather
  than edit, and name what would retire the decision.
- **The bar is a choice worth arguing.** Where the project simply does what its
  framework does, or a one-line comment at the setting carries the reasoning,
  the comment is enough. A decision about one behavior goes beside it, in
  [internals.md](domain-architecture-internals.md#put-each-decision-under-the-behavior-it-explains-as-why-).
