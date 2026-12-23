# Testing Strategy

What a project's `docs/guidelines/testing.md` holds: which suite each test goes
in, what the tests are built from, the patches they make, and what no automated
test covers. Read it before writing or restructuring that file, or adding a
suite, a shared fake, a patch, a known gap or a manual check to it. The file is
[rules](../writing.md#rules), written as [guidelines.md](guidelines.md)
describes, and it applies the shared rules of
[coding/testing.md](../../coding/testing.md) to the project.

<!-- toc -->
**On this page**

- [Keep the testing strategy in `docs/guidelines/testing.md`](#keep-the-testing-strategy-in-docsguidelinestestingmd)
- [Hold it to the template's sections, in order](#hold-it-to-the-templates-sections-in-order)
- [List every patch in the Patches table](#list-every-patch-in-the-patches-table)
- [Record what no automated test covers, and how it is checked instead](#record-what-no-automated-test-covers-and-how-it-is-checked-instead)
<!-- tocstop -->

## Keep the testing strategy in `docs/guidelines/testing.md`

Every project with tests keeps its testing strategy, and every other testing
instruction it has, in `docs/guidelines/testing.md`, so its guidelines are a
directory whose entry file is `docs/guidelines/README.md`
([layout.md](../layout.md#keep-the-projects-guidelines-at-conventional-paths)).
The entry file indexes it under `## Area conventions`, with the paths of the
tests and of the test helpers. Start it from
[templates/testing.md.template](../templates/testing.md.template), written for
nbkp.

**Why:** a contributor about to write a test finds every testing instruction in
one file, under the same name in every project. Under `docs/guidelines/`, the
plugin lists it in every session for the paths the entry file gives it
([layout.md](../layout.md#keep-the-projects-guidelines-at-conventional-paths)),
so it is read when a change reaches the tests.

**Checked by:** `lint-docs`.

**Not checked:** it takes judgement whether every testing instruction is there,
and `template-sections` accepts the entry file's link anywhere, not only under
`## Area conventions`.

- **How to run the tests stays in `docs/building-and-testing.md`**, with the
  generated task reference. testing.md says what goes in each suite, and links
  there for the commands.
- **An exception to a shared testing rule**, such as scripts left untested,
  stays in the entry file's `## Exceptions` with the others, where
  `exception-shape` checks it.
- `docs lint` asks for the file once the project tracks a test file
  (`required-doc`), and checks its sections and the entry file's link to it
  (`template-sections`), as
  [layout.md › Check the documents with `docs lint`](../layout.md#check-the-documents-with-docs-lint)
  lists.

## Hold it to the template's sections, in order

Its sections, in this order and each only when it has content:

| Section | Holds |
|---|---|
| `## Suites` | each suite: its task, its paths, what belongs in it and what it needs (Docker, a real filesystem, the network), and what a test must respect to run in parallel with the others |
| `## Building blocks` | the deciders, fakes, factories and real resources the tests are built from, and where each lives, in the order [coding/testing.md › Control what a test needs](../../coding/testing.md#control-what-a-test-needs-with-a-decider-a-fake-or-a-cheap-real-resource) sets |
| `## Rules` | the project's own testing rules, each a `###` heading with its `**Why:**` |
| `## Patches` | the patch table ([below](#list-every-patch-in-the-patches-table)) |
| `## Known gaps` | the behaviour no automated test covers, why, and what covers it instead ([below](#record-what-no-automated-test-covers-and-how-it-is-checked-instead)) |
| `## Manual testing` | what is checked by hand, when, and how |

**Why:** the same section answers the same question in every project, so a
reader moving between projects knows where to look, and `template-sections`
checks the order.

**Checked by:** `lint-docs` (`template-sections`).

- Only the `###` headings under `## Rules` are rules, held to `rule-why`. The
  other sections describe, and may use `###` headings to group what they hold.

## List every patch in the Patches table

Give each file that patches one row: the file, what it replaces, the category
from
[coding/testing.md › Patch only in the three documented cases](../../coding/testing.md#patch-only-in-the-three-documented-cases-and-list-each-one),
why, and what would retire it.

```markdown
| File | What it replaces | Category | Why | Retires when |
|---|---|---|---|---|
| `tests/remote/test_docker_testkit.py` | `docker.from_env` | (a) | checks the port binding handed to the Docker SDK without a Docker daemon | the container starters take the client as a parameter |
```

**Why:** the table is the one list of reasons, which the `noqa` comment at each
patch shortens
([python-tooling.md › Enforce the patching rule](../../project-setup/python-tooling.md#enforce-the-patching-rule)).
A patch with no row is one nobody decided to keep, and a row with no retirement
condition is never removed.

**Not checked:** a check is not written yet: it would compare the files that
import with `noqa: TID251` with the rows of the Patches table.

- A project that patches nothing leaves the section out.

## Record what no automated test covers, and how it is checked instead

Under `## Known gaps`, list each behaviour the suites leave out on purpose, why,
and what covers it instead: a unit test of its parts, another suite, a manual
check. Under `## Manual testing`, list each check done by hand, when to do it
(before a release, after upgrading a dependency) and its steps. When the steps
grow into a document of their own, as
[writing.md › Write one kind per document](../writing.md#write-one-kind-per-document)
describes, move them to a how-to guide under `docs/` and link it from the
check.

**Why:** a gap nobody wrote down reads as an oversight: it gets filled at a cost
the project already decided against, or taken for covered. A manual check with
no trigger is never run.

**Not checked:** it takes judgement: which behaviour the suites leave out on
purpose is a decision only this section records.
