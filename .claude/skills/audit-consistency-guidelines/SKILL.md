---
description: Audit the shared guidelines in this repository against every iglootools project's own (AGENTS.md, CONTRIBUTING.md, docs/guidelines.md and every other guidelines file) for contradictions, stale exceptions and links, rules restated instead of cited, rules several projects carry that common lacks, and questions the projects answer differently, with parallel auditors, and write a report with an ID for every finding. Start it only when the user asks for it: it runs several agents and takes a while.
argument-hint: "[project ...] [only:cat,cat | skip:cat,cat]"
---

Audit the consistency of the guidelines across the iglootools repositories.
Arguments: $ARGUMENTS

Follow `.claude/audit-consistency/procedure.md` with what this file sets out.
The area is `guidelines`, and common is not audited as a project: its
guidelines are the shared side.

## Files in scope

- **Common's side**: `guidelines/**/*.md`; the plugin's prompts that route to
  them, `skills/**/*.md`, `audit/*.md`, `agents/*.md` and `hooks/*.sh`, which
  must cite the guidelines rather than restate them; and common's own
  `AGENTS.md` and `CONTRIBUTING.md`.
- **A project's side**: `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`,
  `docs/guidelines.md`, `docs/guidelines/**/*.md`, every other `guidelines.md`
  and `guidelines/**/*.md`, `.claude/skills/**/SKILL.md` and
  `.claude/agents/*.md`.

Config-level exceptions, such as a `# noqa` with its reason or a commented ruff
ignore, are out of scope here: `audit-consistency-build` covers the build files,
and `/iglootools:audit-full` the code.

## Area notes

Pass these to every auditor as the `Area` line:

```text
guidelines. Read guidelines/documentation/layout.md (where a project keeps its
guidelines), guidelines/documentation/documents/guidelines.md (what its entry
file holds), guidelines/documentation/documents/agents-md.md (Keep AGENTS.md a
short index) and guidelines/documentation/writing.md (Give each fact one home,
and link to it). A project cites a shared rule with a
one-line link into github.com/iglootools/common/blob/main/guidelines/.
The plugin's skills, runbooks, agents and hooks route to guideline files and must
restate no rule. A project's AGENTS.md is an index: any rule in it is a `dup` of the
guideline that states it, or a rule at the wrong level.
```

## Passes

Start these, each with the categories chosen in the procedure's step 2 that it
owns:

| Pass | Categories | Repositories |
|---|---|---|
| `common` | `conflict`, `dup` | common |
| `project <name>`, one per project with files in scope | `conflict`, `stale`, `dup` | common and that project |
| `cross-project` | `promote`, `diverge` | common and every project |
