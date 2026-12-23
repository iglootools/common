# AGENTS.md

What a project's `AGENTS.md` holds, and what it leaves to other documents. Read
it before writing `AGENTS.md` or adding a line to it. It is an
[index](../writing.md#index), read by every coding agent in every session.

## Keep `AGENTS.md` a short index

`AGENTS.md` at the project root is what every coding agent reads first. It is an
index, not a manual: what the project is, the commands that build and check it,
the guidelines to read, where the documentation index is, and what only an agent
needs, such as which MCP server answers questions about a framework that moves
faster than any model's training data.

**Why:** it is read in every session, so every line costs, and a rule kept only
there is invisible to the people who review the agent's work.

**Checked by:** `lint-docs` (`template-sections`, `agents-md-size`,
`agents-md-import`).

Start from [templates/AGENTS.md.template](../templates/AGENTS.md.template),
written for nbkp.

- **Point at `CONTRIBUTING.md` instead of listing documents.** It is the one
  index of the documentation, and a second list drifts from it.
- **Link, do not `@`-import.** An import loads the document into every session,
  needed or not. Write paths as links or in backticks: Claude Code treats a bare
  `@path` as an import.
- **Hold it to an index's limits**, as
  [writing.md › Say when to go there, not what is inside](../writing.md#say-when-to-go-there-not-what-is-inside)
  sets them. Since it is read in every session, what applies only to some files
  belongs in the document that covers them, and nothing agents already receive
  is restated: the shared guidelines, the project's documents,
  `docs/guidelines.md`.
- **Commands may stay, rules may not**: the commands that build and check the
  project, with when to run them, as
  [writing.md › Give each fact one home](../writing.md#give-each-fact-one-home-and-link-to-it)
  allows for commands a reader follows; the rule behind each is cited.
