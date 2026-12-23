# Testing Guidelines

How code is tested in an iglootools project: what gets a test, how a test
controls what it needs, and when it may patch, in any language and then in
Python. Read it before writing or changing a test, a fake or a test helper,
or adding a parameter a test needs to control.
[general.md](general.md) holds the rules for the code under test, and
[python-tooling.md › Tests](../project-setup/python-tooling.md#tests) how a
Python project runs its suites and enforces the patching rule.

<!-- toc -->
**On this page**

- [General](#general)
  - [Give every new behaviour a test](#give-every-new-behaviour-a-test)
  - [Control what a test needs with a decider, a fake or a cheap real resource](#control-what-a-test-needs-with-a-decider-a-fake-or-a-cheap-real-resource)
  - [Patch only in the three documented cases, and list each one](#patch-only-in-the-three-documented-cases-and-list-each-one)
- [Python](#python)
  - [Name a test after the behaviour it checks](#name-a-test-after-the-behaviour-it-checks)
  - [Build serialized test data from the models](#build-serialized-test-data-from-the-models)
  - [Make a seam a keyword parameter whose default is the real function](#make-a-seam-a-keyword-parameter-whose-default-is-the-real-function)
<!-- tocstop -->

## General

### Give every new behaviour a test

Put it in the suite the project's testing strategy,
`docs/guidelines/testing.md`, assigns it to
([documents/testing.md](../documentation/documents/testing.md)).

**Why:** a behaviour no test covers can break in any later change without
anything failing.

**Not checked:** it takes judgement: whether a change adds behaviour, and which
suite it belongs in, is a reading of the change.

### Control what a test needs with a decider, a fake or a cheap real resource

Use the first that fits:

1. **A decider**: the decision as a pure function over plain values (what to
   report, which exit code), tested with plain values; a few wiring tests cover
   the code that gathers its inputs and acts on its answer.
2. **An injected dependency**: a parameter defaulting to the real implementation
   (command runner, clock, environment, tool locator), given a fake in the test.
   Keep the fakes in one shared test module, and pass real values, not
   stand-ins: a real result, a real model, a config file under the test's
   temporary directory.
3. **A cheap real resource**: a child process, a temporary directory, an
   in-process server.

**Why:** a patched test is tied to where the code looks a name up: it passes
against code that no longer calls it, and breaks on a refactor of the lookup.

**Not checked:** it takes judgement: which of the three fits a test is a reading
of the code under test.

### Patch only in the three documented cases, and list each one

(a) a third-party boundary the project wraps, when a real instance needs
infrastructure the test cannot have; (b) a fault no real resource can produce
where the test needs it; (c) process-global state to isolate from the
developer's machine, such as a home directory.

**Why:** an enforced list keeps each patch an exception, not a precedent.

**Checked by:** `lint-ruff`, `lint-setup`.

**Not checked:** a check is not written yet: it would compare each `noqa:
TID251` with the rows of the Patches table.

- The project lists each patch in `docs/guidelines/testing.md` › Patches, as
  [documents/testing.md](../documentation/documents/testing.md#list-every-patch-in-the-patches-table)
  describes. A tool enforces the list, so a new patch fails the build until
  removed or listed.
- Patches already in place on adoption are listed as **pending**: the guard
  stops new ones on day one, and the table is the work left.
- A test never touches the developer's real environment: a user-level secret
  store, config or SSH configuration. Choose a test backend once for the suite,
  or pass the path in.
- That includes the repository the suite runs from. A suite that runs git
  clears the variables pointing git at a repository (`GIT_DIR` and the rest)
  before its first test: `git rebase --exec` in a worktree, and git hooks, set
  them, and they override the directory a test runs git in. The Python setup is
  [python-tooling.md › Run the tests apart from the repository that starts them](../project-setup/python-tooling.md#run-the-tests-apart-from-the-repository-that-starts-them).

## Python

The Python form of the rules [above](#general), enforced as
[python-tooling.md](../project-setup/python-tooling.md#enforce-the-patching-rule)
sets up.

### Name a test after the behaviour it checks

`test_<module>.py` files mirror the package, tests group in `Test<Subject>`
classes, and each name is `test_<subject>_<outcome>[_when_<condition>]`
(`test_failed_open_is_not_kept`).

**Why:** a failing test's name says which behaviour broke.

**Not checked:** it takes judgement: whether a name says the behaviour and its
outcome is a reading of the test.

### Build serialized test data from the models

Write a test's YAML or JSON input by dumping the model (`model_dump`, then the
serializer), not as a hand-written string.

**Why:** a hand-written string keeps passing after the model's fields change,
testing a format the code no longer reads.

**Not checked:** it takes judgement: which strings are serialized models is a
reading of the test.

### Make a seam a keyword parameter whose default is the real function

Run the whole suite after introducing one, not only the tests you converted.

**Why:** the default is bound when the function is defined, so a test that still
patches the module attribute no longer reaches the code, and keeps passing
without testing anything.

**Not checked:** it is a step of the work, running the whole suite after adding
a seam, which no file records.

- Patching means `unittest.mock` and pytest's `monkeypatch` fixture. Changing
  directory is not (use `contextlib.chdir`), nor is choosing a backend through a
  library's own API.
- [Real values, not stand-ins](#control-what-a-test-needs-with-a-decider-a-fake-or-a-cheap-real-resource)
  matter more in Python: a `Mock` accepts any attribute access, so a typo or a
  renamed field still passes.
