# Documentation Layout

Where an iglootools project keeps its documentation, which documents it writes
and under what names, and how agents are pointed at them. Read this when adding,
renaming or restructuring `README.md`, `CONTRIBUTING.md`, `AGENTS.md` or
anything under `docs/`.

The documentation is written for people, in the project's docs; `AGENTS.md`,
skills and hooks only decide when an agent reads it, as
[Documentation for people first](../philosophy.md#documentation-for-people-first-agent-configuration-for-the-gaps)
argues. How to write each kind of document is in [writing.md](writing.md), and
what a particular document holds is in its file under `documents/`, listed in
the [index](README.md).

<!-- toc -->
**On this page**

- [Where documentation lives](#where-documentation-lives)
  - [Keep the project's guidelines at conventional paths](#keep-the-projects-guidelines-at-conventional-paths)
  - [Split `README.md`, `CONTRIBUTING.md` and `docs/` by reader](#split-readmemd-contributingmd-and-docs-by-reader)
- [What to write](#what-to-write)
  - [Write the documents the project's shape calls for, one name per role](#write-the-documents-the-projects-shape-calls-for-one-name-per-role)
- [Keeping it true](#keeping-it-true)
  - [Generate references from the code, and check them](#generate-references-from-the-code-and-check-them)
  - [Give every document longer than two screens a generated table of contents](#give-every-document-longer-than-two-screens-a-generated-table-of-contents)
  - [Check the documents with `repo docs lint`](#check-the-documents-with-repo-docs-lint)
  - [Update every document a change reaches](#update-every-document-a-change-reaches)
<!-- tocstop -->

## Where documentation lives

### Keep the project's guidelines at conventional paths

A project's guidelines take one of two forms, never both: a single
`docs/guidelines.md`, or a `docs/guidelines/` directory, subfolders allowed,
whose entry file is `docs/guidelines/README.md`. A subsystem may add its own,
in the same two forms: `<dir>/guidelines.md`, or `<dir>/guidelines/**/*.md`.
They govern every file under `<dir>`. The guidelines write `docs/guidelines.md`
for the entry file, whichever form a project uses. What the entry file holds is
in
[documents/guidelines.md](documents/guidelines.md#hold-the-entry-file-to-rules-and-links-in-the-templates-order).

**Why:** the plugin finds these files by their path, not by being pointed at
them. Guidelines kept next to the code they govern are found by whoever changes
that code, as
[Let the people who own an area set its conventions](../philosophy.md#documentation-for-people-first-agent-configuration-for-the-gaps)
argues. A `guidelines.md` beside a `guidelines/` directory leaves the reader to
guess which one is the entry.

**Checked by:** `lint-docs`.

- **A second file turns the single file into a directory**: `guidelines.md`
  moves to `guidelines/README.md`, its links move with it, and the new file goes
  beside it. A project with tests has its testing strategy there, so its entry
  file is `docs/guidelines/README.md`. `repo docs lint` reports a
  `guidelines.md` beside a `guidelines/` directory as `guidelines-form`.

- **Anything long moves into its own file under `docs/guidelines/`**, linked
  from the entry under a heading that names the task, such as an implementation
  checklist (adding a CLI command, a config field, a migration). The testing
  strategy has a fixed name, `docs/guidelines/testing.md`
  ([documents/testing.md](documents/testing.md)).

- **An area's conventions live with the area.** The people who own it write
  them. An area that is one directory (storage, the event schema) gets that
  directory's `guidelines.md`, and nothing needs to point at it. An area spread
  across directories gets `docs/guidelines/<area>.md`, indexed from the entry
  with the paths it governs, since a document only mentioned in prose is not
  read when a change reaches the area. photree's index:

  ```markdown
  ## Area conventions

  Read the linked document in full before changing files under these paths.

  | Paths | Conventions |
  |-------|-------------|
  | `photree/cli/`, `photree/*/cli/` — and adding a command anywhere | [cli.md](./guidelines/cli.md) — command hierarchy, options, progress, exit codes |
  ```

- **Decisions about the project's own stack**, such as which linter, which
  framework feature, or how far to follow an upstream template, are not
  exceptions. They go in the
  [architecture decision record](documents/architecture-decision-record.md).

### Split `README.md`, `CONTRIBUTING.md` and `docs/` by reader

| File | Reader | Holds |
|---|---|---|
| `README.md` | someone deciding whether to use the project | the case for the project, and links to everything else, as [documents/readme.md](documents/readme.md) describes |
| `CONTRIBUTING.md` | someone changing it | the index of the contributor documentation, one line per document — nothing else |
| `docs/` | either | every document longer than a README section, user-facing and contributor-facing alike |

**Why:** a prospective user does not need the build instructions, and a
contributor needs more than the pitch.

**Checked by:** `lint-docs`.

- **Every project has a `CONTRIBUTING.md`**, even one with no `docs/`, where it
  indexes whatever plays those roles and says why its shape differs. GitHub
  links it from the pull request and issue forms, and agents read it to find
  everything else. Start from
  [templates/CONTRIBUTING.md.template](templates/CONTRIBUTING.md.template),
  delete the lines for documents the project does not have, and add the ones
  only it has.
- **Link with relative paths**, so links resolve on GitHub, in the editor and in
  a fork alike. The one exception is a README that PyPI also renders
  ([documents/readme.md](documents/readme.md#make-the-readme-a-pitch-that-links-out)).
  Link to the shared guidelines at `https://github.com/iglootools/common/...`
  rather than naming a file in prose, so the link checker notices when it is
  renamed.

## What to write

### Write the documents the project's shape calls for, one name per role

Create each document when the project has something to put in it, not as an
empty placeholder. Every project uses the same name per role, matching the title
(`# Building and Testing` lives in `building-and-testing.md`).

**Why:** a contributor moving between projects finds the same document under the
same name.

**Checked by:** `lint-docs`.

**For contributors:**

| Path | Holds | Write it when |
|---|---|---|
| `docs/setup-development-environment.md` (not `project-setup.md`, which collides with the shared guidelines' `project-setup/` about configuring a repository) | how to get the project running: the toolchain, the editor, installing the plugin | always |
| `docs/building-and-testing.md` (not `build-test.md`) | the task reference, [generated from the task descriptions](../project-setup/mise.md#generate-the-task-reference-from-the-task-descriptions), and how to build the project and run its tests | always |
| `docs/continuous-integration.md` (not `ci.md`) | every workflow, what triggers it and what it runs ([workflows.md](../project-setup/workflows.md#list-every-workflow-in-docscontinuous-integrationmd)), and the [GitHub settings](documents/continuous-integration.md) the workflows and the merges depend on | the repository has a workflow or a setting to record |
| `docs/releasing-and-publishing.md` (not `release-publish.md`) | how a release is cut and re-run, and the publishing target's configuration; what each release workflow runs is in `continuous-integration.md` | the project releases anything |
| `docs/architecture.md` | how the code is structured: its components, modules or layers, how they relate and what depends on what, the reasoning behind the import contracts, and where a new piece of code goes | there is more than one module |
| `docs/internals.md` | runtime behavior and the reasoning behind it: algorithms, on-disk formats, the external commands invoked, and design decisions as `Why …` subsections next to the behavior they explain | the behavior is not obvious from the code, or a decision would otherwise be relitigated |
| `docs/architecture-decision-record.md` (not `adr/`, `decisions.md`) | the [decision log](documents/architecture-decision-record.md) | a choice worth arguing has been made |
| `docs/guidelines/testing.md` | the [testing strategy](documents/testing.md): which suite each test goes in, what the tests are built from, the patches they make, and what no automated test covers | the project has tests |
| `docs/guidelines/<area>.md`, `<dir>/guidelines.md` | an area's conventions, written by the people who own it | an area has [conventions of its own](#keep-the-projects-guidelines-at-conventional-paths) |

**For both**, linked from the README and from `CONTRIBUTING.md`:

| Path | Holds | Write it when |
|---|---|---|
| `docs/domain.md` | the concepts the code models, in the domain's vocabulary: what each one is, how they relate, and the invariants between them; ends with a glossary | the project models anything a newcomer would have to learn — nearly always |
| `docs/cli-reference.md` | every command, option and argument | the project ships a CLI — [generate it](#generate-references-from-the-code-and-check-them) |
| `docs/config-reference.md` | every configuration field: type, default, validation rule; examples under `docs/config-examples/` | the project reads a configuration file |

**For users**, linked from the README:

| Path | Holds |
|---|---|
| `docs/installation.md` | system requirements, install commands, optional extras, shell completion |
| `docs/usage.md` | worked examples by task, linking to the references for the exhaustive lists |
| `docs/features.md` | the full feature list the README summarizes |
| `docs/tutorial.md` | one end-to-end walkthrough of a realistic setup, when usage examples are not enough |

- **Each document is one kind**, written as [writing.md](writing.md)
  describes. A document with rules of its own, such as the README, `AGENTS.md`
  or `domain.md`, has a file under `documents/` saying what it holds, listed in
  the [index](README.md).
- **Renaming a document changes every file that points at it**: the
  `CONTRIBUTING.md` line, cross-links, the README's
  absolute URLs, and any `description` in `mise.toml`. Search for the old name:
  the link checker runs on a schedule and cannot see a name mentioned without a
  link.

## Keeping it true

### Generate references from the code, and check them

Generate what can be derived from the code, and fail the build when the
committed copy differs.

**Why:** a hand-kept reference drifts from the code without failing anything; a
generated one with a check cannot.

**Checked by:** `lint-clidocs`, `lint-depgraph`.

| Generated | From | Checks | Command |
|---|---|---|---|
| `docs/cli-reference.md` — the whole file | the Typer app | `clidocs` / `lint-clidocs` | `iglootools repo docs cli` |
| the field tables in `docs/config-reference.md` | the config models | `configdocs` / `lint-configdocs` | [the project's own command](../project-setup/iglootools-cli.md#put-a-projects-own-development-commands-in-iglootools-project), since the models are its own |
| the Module Overview in `docs/architecture.md` | the import graph | `depgraph` / `lint-depgraph` | `iglootools repo docs depgraph` |
| the "On this page" list in each long document | its `##` and `###` headings | `toc` / `lint-toc` | `iglootools repo docs toc` |

- **`iglootools repo checks gen` runs every generator**, iglootools'
  own and the project's, such as `configdocs`,
  declared under `[tool.iglootools.commands.gen]`
  ([iglootools-cli.md › Declare the project's own commands](../project-setup/iglootools-cli.md#declare-the-projects-own-commands)).

- **In a project that is not a package itself**, whose command is a
  [workspace member](../project-setup/iglootools-cli.md#set-the-package-up-as-a-uv-workspace-member),
  name that member for `clidocs` and `depgraph`: `package` under
  `[tool.iglootools]`, and `cli-name` under `[tool.iglootools.docs]`.

- **Every generator is also a lint of the same name**, which runs it with
  `--check`: it exits non-zero when the output would change, and names what
  regenerates it. That holds for iglootools' generators and the project's own.

- **Mark what is generated, in the file.** A whole generated file starts with
  `<!-- AUTO-GENERATED by: iglootools repo docs cli — do not edit manually -->`.
  A generated section inside a hand-written document is fenced, and what the
  generator cannot derive goes in the prose outside the markers:

  ```markdown
  <!-- BEGIN CONFIGREF:VOLUMES (auto-generated by: iglootools-nbkp docs config-reference — do not edit manually) -->
  …
  <!-- END CONFIGREF:VOLUMES -->
  ```

  Keep the Markdown formatter out of both, or it reformats what the generator
  wrote and its lint fails on the next run:
  [formatting.md](../project-setup/formatting.md#leave-generated-documents-to-their-generator).

- **Broken links** are caught by the shared link checker — see
  [shared-workflows.md](../project-setup/shared-workflows.md#call-the-shared-link-checker-instead-of-copying-it).

### Give every document longer than two screens a generated table of contents

Every Markdown document of 80 lines or more with a `##` or `###` heading carries
one "On this page" list, generated from those headings between `<!-- toc -->`
and `<!-- tocstop -->`, after the opening paragraph and before the first
section. `lint-toc` fails on a document that needs one and has none, on one with
two, and on one out of date; `iglootools repo docs toc` adds and regenerates
them.

**Why:** the list shows a reader the whole document before they scroll, and lets
an agent pick the section it needs instead of reading the file whole.

**Checked by:** `lint-toc`.

- **Length, not heading depth, decides:** a long page of `##` sections needs the
  list as much as a nested one. A shorter document may keep a list it has.
- **Exempt, and left out by the command itself:** `AGENTS.md`, `CLAUDE.md` and
  `SKILL.md`, which agents read whole; and whole generated files, which start
  with `<!-- AUTO-GENERATED`.
- **Exempt anything else in `[tool.iglootools.docs] toc-exclude`**, with a
  comment saying why: other prompts an agent loads (common's `agents/*.md` and
  `skills/**`), or pages whose site renders its own table of contents
  (`content/**`).

### Check the documents with `repo docs lint`

The `lint-docs` check runs [`iglootools repo docs lint`](../iglootools-usage.md)
in every project, as part of `lint`.

**Why:** a broken link or a misplaced section otherwise lasts until a reader
trips over it, and renaming a heading breaks links in files nobody opened.

**Checked by:** `lint-docs`.

- It checks, each finding naming its rule:

  <!-- BEGIN RULES: generated by `iglootools common guidelines rule-tables`, do not edit by hand -->

  | Rule | Checks |
  |---|---|
  | `required-doc` | the documents every project has: `README.md`, `CONTRIBUTING.md`, `AGENTS.md`, `docs/setup-development-environment.md`, `docs/building-and-testing.md`, the guidelines entry file, `docs/releasing-and-publishing.md` where a `release.yml` or `publish.yml` releases, `docs/guidelines/testing.md` where git tracks a test file, `docs/cli-reference.md` where a Python project installs a command, and `docs/architecture.md` where it has more than one module ([Write the documents the project's shape calls for](#write-the-documents-the-projects-shape-calls-for-one-name-per-role)) |
  | `guidelines-form` | no `guidelines.md` beside a `guidelines/` directory, in `docs/` or a subsystem ([Keep the project's guidelines at conventional paths](#keep-the-projects-guidelines-at-conventional-paths)) |
  | `template-sections` | `AGENTS.md`'s three sections, `CONTRIBUTING.md`'s Guidelines, the guidelines entry file's sections and the testing strategy's, each in its template's order, and the entry file's link to the testing strategy ([documents/agents-md.md](documents/agents-md.md#keep-agentsmd-a-short-index), [documents/guidelines.md](documents/guidelines.md#hold-the-entry-file-to-rules-and-links-in-the-templates-order), [documents/testing.md](documents/testing.md#hold-it-to-the-templates-sections-in-order)) |
  | `exception-shape` | each exception's `Overrides [...]`, `**Why:**` and `**Retires when:**` or `**Never retires:**` ([Write each departure](../applying-the-guidelines.md#write-each-departure-and-its-reason-where-a-reader-will-hit-it), [Name the condition that retires it](../applying-the-guidelines.md#name-the-condition-that-retires-it)) |
  | `agents-md-size`, `agents-md-import` | `AGENTS.md` under 80 lines, and no `@path` import ([documents/agents-md.md](documents/agents-md.md#keep-agentsmd-a-short-index)) |
  | `doc-trio` | `domain.md`, `architecture.md` and `internals.md` link each other from their opening, and `domain.md` ends with its glossary ([Link the other two from the opening](documents/domain-architecture-internals.md#link-the-other-two-from-the-opening), [End with a glossary every other document draws on](documents/domain-architecture-internals.md#end-with-a-glossary-every-other-document-draws-on)) |
  | `adr-shape`, `adr-append-only` | each decision numbered in order, with its date, status, Context, Decision and Consequences, and none on the default branch edited but for its status and its links' targets ([documents/architecture-decision-record.md](documents/architecture-decision-record.md#record-architectural-decisions-in-an-append-only-log)) |
  | `rule-why` | each rule of a guidelines file gives its `**Why:**`, a heading with headings under it being a group unless it gives one itself; in the entry file and the testing strategy, only the `###` headings under `## Exceptions` and `## Rules` are rules ([documents/guidelines.md](documents/guidelines.md#state-the-rule-then-why-then-the-details)) |
  | `rule-checked` | each rule of a guidelines file names the tasks of the checks that enforce it after `**Checked by:**`, the kind of reason none does after `**Not checked:**`, or both ([documents/guidelines.md](documents/guidelines.md#say-which-check-enforces-the-rule-or-why-none-does)) |
  | `broken-link`, `self-link` | every relative link leads to a tracked file and, with an anchor, to one of its headings; and no document but the README links to its own repository by URL ([Split `README.md`, `CONTRIBUTING.md` and `docs/` by reader](#split-readmemd-contributingmd-and-docs-by-reader)) |
  | `plain-words` | no inflated word or phrase from the list in [writing.md › Write plainly](writing.md#write-plainly-in-short-sentences-and-common-words), outside code, comments and link targets |

  <!-- END RULES -->

- **Leave a site's pages out with `--exclude <glob>`**, with a comment saying
  why: their links are the site's routes, not files (`content/**`).

- **Silence a finding with an HTML comment** naming the rule and the reason, at
  the end of its line or alone on the line above:
  `<!-- iglootools: ignore=rule-why it maps the workflows, not a rule -->`.

### Update every document a change reaches

Before calling a change done, update the documents this table names for it, in
the same pull request. Skip the ones the project does not have.

| A change to | Updates |
|---|---|
| a command, an option or its help text | `docs/cli-reference.md` (`iglootools repo docs cli`); `docs/usage.md` when it changes how a task is done |
| a configuration field, its default or a validation rule | `docs/config-reference.md` (`iglootools-<project> docs config-reference`, then the prose the generator cannot derive); `docs/config-examples/`; `docs/usage.md` |
| what the project can do | `docs/features.md`, and the README's summary of it |
| a concept, an entity, an invariant or a naming convention | `docs/domain.md` |
| a runtime behavior, a persisted format or an external command | `docs/internals.md` |
| a module, what may depend on it, a framework, or where a new kind of code goes | `docs/architecture.md` (`iglootools repo docs depgraph` for its graph) and the import-linter contracts |
| a system requirement or an install step | `docs/installation.md` |
| the toolchain, the editor or an environment variable of the development setup | `docs/setup-development-environment.md` |
| a mise task | its `description`, then the task reference in `docs/building-and-testing.md` |
| a workflow, or a GitHub setting | `docs/continuous-integration.md` |
| how a release is cut or published | `docs/releasing-and-publishing.md` |
| a test suite, a shared fake, a patch in a test, or a behaviour left untested | `docs/guidelines/testing.md` |
| a choice worth arguing | a new entry in `docs/architecture-decision-record.md` |
| a document's name or place | every file that points at it, as [above](#write-the-documents-the-projects-shape-calls-for-one-name-per-role) |

**Why:** a document the change forgot is noticed later, by a reader who finds it
wrong.

**Not checked:** judgement.

- **A project writes down only the rows this table cannot know**, such as the
  files that adding a data source touches, under `## Documentation` in its
  [entry file](documents/guidelines.md#hold-the-entry-file-to-rules-and-links-in-the-templates-order).
  It leaves the section out when it has none, and never repeats a row from here.
