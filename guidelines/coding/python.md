# Python Guidelines

The Python form of the rules in [general.md](general.md) and
[cross-cutting-concerns/](../cross-cutting-concerns/README.md), and the rules
only Python has. Read it before changing Python code. The Python form of the
testing rules is in [testing.md › Python](testing.md#python). Building,
packaging and checking a Python project is
[python-tooling.md](../project-setup/python-tooling.md)'s.

<!-- toc -->
**On this page**

- [Functional Style](#functional-style)
  - [Build a collection in one expression, not by appending](#build-a-collection-in-one-expression-not-by-appending)
  - [Prefer `match` and explicit branches over chains and early returns](#prefer-match-and-explicit-branches-over-chains-and-early-returns)
  - [Freeze every data class, but write exceptions as plain classes](#freeze-every-data-class-but-write-exceptions-as-plain-classes)
- [Domain Types](#domain-types)
  - [Give a domain value its own type, not a bare `str` or `int`](#give-a-domain-value-its-own-type-not-a-bare-str-or-int)
  - [Pick the lightest type that holds the value's rules](#pick-the-lightest-type-that-holds-the-values-rules)
  - [Convert to the type where the value enters, and never check it again](#convert-to-the-type-where-the-value-enters-and-never-check-it-again)
- [Style](#style)
  - [Write structured multi-line strings with `dedent`](#write-structured-multi-line-strings-with-dedent)
  - [Annotate every function, including its return type](#annotate-every-function-including-its-return-type)
- [Naming](#naming)
  - [Follow PEP 8 casing](#follow-pep-8-casing)
  - [Name a package after its domain slice, and its layers by fixed names](#name-a-package-after-its-domain-slice-and-its-layers-by-fixed-names)
  - [Name a class by its role](#name-a-class-by-its-role)
  - [Start a function's name with the verb that says what the caller gets](#start-a-functions-name-with-the-verb-that-says-what-the-caller-gets)
  - [Name a parameter by the word its CLI option or role uses](#name-a-parameter-by-the-word-its-cli-option-or-role-uses)
- [Errors](#errors)
  - [Raise every error, and handle every kind a caller catches](#raise-every-error-and-handle-every-kind-a-caller-catches)
  - [Give an error a kind and its fields, and subclass what callers catch](#give-an-error-a-kind-and-its-fields-and-subclass-what-callers-catch)
  - [Catch only the exceptions you handle, and chain the ones you translate](#catch-only-the-exceptions-you-handle-and-chain-the-ones-you-translate)
  - [Never use `assert` for a check production depends on](#never-use-assert-for-a-check-production-depends-on)
- [Resources](#resources)
  - [Open every resource in a `with` block](#open-every-resource-in-a-with-block)
- [Imports](#imports)
  - [Import at module level, and defer with `lazy import`](#import-at-module-level-and-defer-with-lazy-import)
- [Console Output](#console-output)
  - [Print through Rich, escaping interpolated text exactly once](#print-through-rich-escaping-interpolated-text-exactly-once)
  - [Expand `~` in the option's callback, then check and resolve the path](#expand--in-the-options-callback-then-check-and-resolve-the-path)
- [Module Boundaries](#module-boundaries)
  - [Change the import-linter contracts deliberately, never to let an edge through](#change-the-import-linter-contracts-deliberately-never-to-let-an-edge-through)
<!-- tocstop -->

## Functional Style

The Python form of
[general.md › Prefer pure functions and immutable data](general.md#prefer-pure-functions-and-immutable-data):
values built in one expression, every branch visible, data that never
changes.

### Build a collection in one expression, not by appending

Build lists from `[*(...), *(...)]` unpacking, conditional
`[item] if cond else []` fragments, comprehensions and helpers that return
lists, not an accumulator (`errors = []; errors.append(...)`). When a step
needs the result of the one before, use a fold. Keep a loop only for what a
fold does badly, in a function of its own.

**Why:** the result's shape is visible where it is defined, and a loop then
tells the reader that something in it needs one.

**Checked by:** `lint-ruff`. **Not checked:** judgement.

- A result computed from independent branches unpacks each branch's
  sub-expression.
- Include keys conditionally with a filtered comprehension:
  `**{k: v for k, v in {...}.items() if v is not None}`.
- Filter with a comprehension or a built-in (`map`, `filter`) instead of a loop
  with `continue`.
- **An item that can fail** goes through a function that returns its outcome,
  the error included, and the comprehension calls that function:
  `[_attempt(task) for task in tasks]`. A run that stops at the first failure
  goes through one helper that returns how many items were done and the error.
- **"Seen before" is usually a question about the whole input**: answer it with
  a dict or a set built from it. `{f.inode: f.path for f in reversed(files)}`
  gives the first path of each inode.
- **Fold when the state is the result, or one running value**: `reduce` with a
  named step function for the first, such as a greedy match that reads what is
  taken from the matches so far; `itertools.accumulate` for the second, with
  `takewhile` to stop, such as the highest position seen so far. State carried
  in a tuple beside the result is harder to read than a loop.
- **Loop for effects, an early exit or a large input**: writes that stop at the
  first failure, pages fetched until the last, or a fold that would copy a
  growing result at each of many items. The function takes and returns plain
  values, so the mutation stays inside it.

### Prefer `match` and explicit branches over chains and early returns

Use `match`-`case` over `if`-`elif`-`else` chains, write the `else` explicitly,
and return a single expression where the logic allows
(`return bool(x) and all(...)` over guard clauses returning `False`).

**Why:** every case is visible at one level, with no implicit path.

**Not checked:** judgement.

### Freeze every data class, but write exceptions as plain classes

Serialized models are frozen pydantic dataclasses, and other data classes are
frozen too. An exception is a plain class that sets its attributes in
`__init__`, never a `@dataclass(frozen=True)`.

**Why:** a frozen value is safe to share. But Python assigns `__traceback__`
(and `add_note` writes `__notes__`) as an exception propagates, for instance
through a `@contextmanager`, and a frozen dataclass replaces the real error with
a `FrozenInstanceError`.

**Checked by:** `lint-python`.

## Domain Types

The Python form of
[Make the right thing easy and the wrong thing hard](../philosophy.md#make-the-right-thing-easy-and-the-wrong-thing-hard):
a value the domain names has a type, so that the checks know what the name says.

### Give a domain value its own type, not a bare `str` or `int`

An identifier, a slug, a version, a SHA, a URL, a secret or a quantity with a
unit takes a type that names it, in every signature, field and mapping key that
carries it: `find_volume(slug: VolumeSlug)`, not `find_volume(slug: str)`.

**Why:** two `str` parameters passed in the wrong order type-check, run, and act
on the wrong thing. A bare `str` also does not say whether it was validated, so
each function checks it again or trusts it, and what can be derived from it is
computed again by each caller.

**Not checked:** judgement.

- **Use an existing type before writing one**: `Path`, `datetime`,
  `timedelta`, `UUID`, `IPv4Address`, a `StrEnum` for a fixed set of values,
  pydantic's `SecretStr`, `AnyUrl` and `ByteSize`.
- **Values that travel together are one type**: a host and its port, an amount
  and its currency, a start and its end.
- **Text with no rules stays a `str`**: a description, a line of output, a
  command's standard error. So does a value used only where it is created, and a
  count or an index that nothing could be confused with.

### Pick the lightest type that holds the value's rules

| The value needs | Use |
|---|---|
| not to be confused with another, and nothing more | `VolumeSlug = NewType("VolumeSlug", str)` |
| a rule, checked where pydantic reads it | `type EnvVarName = Annotated[str, Field(pattern=...)]` |
| both | `Annotated[VolumeSlug, Field(pattern=...)]`, over the `NewType` |
| a rule that holds however it is built, or something derived from it | a frozen class around it, with the rule in the class and what is derived as properties |
| to stay out of logs and output | `SecretStr`, or `SecretBytes` ([security.md](../cross-cutting-concerns/security.md#keep-secrets-out-of-logs-output-and-history)) |

**Why:** each protects against something different, and neither of the first two
fails when it is relied on for the other. `NewType` checks nothing at runtime,
and `Annotated` is still a `str` to ty.

**Not checked:** judgement.

- **`Annotated` does nothing outside pydantic.** A pydantic model, a pydantic
  dataclass or a `TypeAdapter` applies its rule. A standard dataclass and a
  plain function accept any `str`, and nothing says so.

- **A class that wraps one value serializes as that value** when it is a
  frozen `RootModel`. A pydantic dataclass writes `{"value": "..."}` instead,
  which changes the file or the JSON output it appears in:

  ```python
  class CommitSha(
      RootModel[Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]], frozen=True
  ):
      """The full SHA of a commit."""

      @property
      def short(self) -> str:
          """Return the abbreviated SHA that git prints."""
          return self.root[:7]

      @override
      def __str__(self) -> str:
          return self.root
  ```

- **A project without pydantic** uses a frozen standard dataclass that raises
  in `__post_init__`. A type is no reason to add the dependency.

- **Do not subclass `str`**: its methods return a plain `str`, so the type is
  lost at the first `.lower()`, and `+` accepts any other string.

### Convert to the type where the value enters, and never check it again

What reads a value from outside (a configuration model, a `parse_` function, an
option's callback) turns it into its type, or refuses it. From there on, only
the type is passed, and it is unwrapped where the value leaves: a command's
arguments, a query, a generated file.

**Why:** a rule checked in one place cannot be forgotten in another, and an
invalid value is reported where the user can see where it came from, not deep in
the core.

**Not checked:** judgement.

- **Only the code that checked a value calls its `NewType`.**
  `VolumeSlug(text)` accepts anything, so calling it elsewhere to satisfy ty
  claims a check nobody made. A test may call it on a literal.
- **A new type keeps the outside format**: a configuration key, a JSON field
  and an option's value read and write as before. Test one round trip:
  `AnyUrl("https://example.com")` prints with a `/` added.

## Style

### Write structured multi-line strings with `dedent`

Use `dedent("""\...""")` for content with structure (YAML, config snippets,
templates), not concatenated lines with `\n` escapes. A short single-line string
such as `"key: value\n"` stays as it is.

**Why:** the string reads as the text it produces.

**Not checked:** judgement.

### Annotate every function, including its return type

**Why:** ty
([setup](../project-setup/python-tooling.md#type-check-with-ty-every-rule-an-error-tests-included))
infers what is not annotated, and an inference can widen to `Unknown`, which
checks nothing. ruff's `ANN` rules report a missing annotation.

**Checked by:** `lint-ruff`, `lint-types`.

## Naming

The Python form of [general.md › Naming](general.md#naming).

### Follow PEP 8 casing

`snake_case` functions, modules and variables, `CamelCase` classes,
`UPPER_SNAKE` constants and enum members, and a leading `_` for anything private
to its module.

**Why:** the code reads like any Python.

**Checked by:** `lint-ruff`. **Not checked:** judgement.

- A model read from or written to a file a user edits keeps snake_case fields
  and maps them to kebab keys through Pydantic's `alias_generator`, not an
  alias per field, so the user still types kebab-case.
- Machine-readable output (JSON keys, CSV headers) uses the fields' snake_case
  names, so a consumer writes `.failure_reason` in `jq` without quoting. A
  command that echoes configuration back (`config show`) keeps its kebab keys.

### Name a package after its domain slice, and its layers by fixed names

A package takes the domain's own noun (`disks/`, `album/`). Layers inside it:

| Name | Holds |
|---|---|
| `cli/` | the Typer commands, one per `<command>_cmd.py` |
| `output.py` / `output/` | presentation: turning results into text, tables or JSON; only `cli/` imports it |
| `handlers.py` / `handlers/` | the [handlers](cli.md#split-a-command-into-its-cli-a-handler-and-the-core), one function per use case: `<verb>(options, *, runtime, observer) -> <Subject>Result` |
| `protocol.py` / `protocol/` | an on-disk or wire format (not `typing.Protocol`) |
| `models.py` | the domain's data types, when they outgrow the module that uses them |
| `testkit.py` / `testkit/` | factories and sample values the tests share |

**Why:** every package reads the same way.

**Not checked:** judgement.

- The packages that already name their handlers otherwise, such as photree's
  `cmd_handler/` or nbkp's `backup/pipeline.py`, keep their names.

### Name a class by its role

- A result is `<Subject>Result`, a plan a decider returns `<Subject>Plan`,
  configuration a user writes `<Subject>Config`.
- A handler takes `<Subject>Options`, sends each `<Subject>Event` to a
  `<Subject>Observer`, a `typing.Protocol` whose methods do nothing by default,
  and returns a `<Subject>Result` holding the plan and each step's outcome.
- A value that says which variant something is is `<Subject>Kind`
  (`PlanKind`), and why a decision went one way, when nothing went wrong, is
  `<Subject>Reason` (`KeepReason`).
- Only an exception is `<Subject>Error`. An enum of problem kinds is
  `<Subject>ErrorKind` for a problem found before an operation runs (a missing
  volume, an invalid config), `<Subject>FailureKind` for how an operation that
  ran went wrong (`MountFailureKind`), and `<Subject>WarningKind` for one that
  does not stop it. The exception carries that kind ([Errors](#errors)).
- Enums subclass `StrEnum`, not `(str, Enum)`, and each member's value is
  `auto()`, its name in lower case: `NO_METADATA = auto()` is `"no_metadata"`.
  Spell a value out only when another program defines it, such as GitHub's
  annotation levels. A value is a stable token, never prose: the sentence a
  user reads is rendered in the
  [external interface](general.md#the-core-and-its-external-interfaces).
- An enum value is written in kebab-case wherever it leaves the process: an
  option's value, a configuration file, saved metadata, JSON output, a rule's
  name in a finding. The code that reads or writes there converts it, with one
  `kebab(member)` helper per project and its inverse where values are read, so
  `NO_METADATA` is `"no-metadata"` to a script. A value written without the
  helper comes out as `no_metadata`, and nothing fails: test each place that
  writes one with a member of several words.
- A `typing.Protocol` is named by its role (`VolumeCommandRunner`,
  `ConvertFile`); a callable type alias ends in `Fn` (`PromptFn`, `WhichFn`).
  Write aliases with `type X = ...`.
- A test double is `Fake<Thing>` as a class, `fake_<thing>()` as a factory.

**Why:** the name tells the reader what kind of thing it is before they open it.

**Checked by:** `lint-ruff`. **Not checked:** judgement.

### Start a function's name with the verb that says what the caller gets

| Verb | Means |
|---|---|
| `load_` / `save_` | read or write a persisted file as a model |
| `read_` / `write_` | read or write raw content |
| `parse_` | text to a value, raising on malformed input |
| `resolve_` | derive a value from configuration or the environment |
| `find_` / `scan_` / `discover_` | search the filesystem |
| `build_` | assemble a structure from parts |
| `compute_` | a pure calculation |
| `check_` | run a check and return its result, without raising for a failed check |
| `validate_` | raise when input is invalid |
| `require_` | raise, or exit at the CLI, when a precondition is missing |
| `plan_` / `classify_` | a decider: plain values in, a decision out |
| `format_` | return the text a person reads for a value; never prints |
| `render_` | return the text of a generated file, or of a block written into one; never prints |
| `print_` | print; only in `cli/` modules |
| `is_` / `has_` | a boolean predicate |

**Why:** the name says whether it raises, prints or touches the disk.

**Not checked:** judgement.

- **`show_` and `display_` are not prefixes.** A helper that returns text is
  `format_`, and one that prints is `print_`. `show` is a command verb
  (`config show`, `show_cmd`), so a helper named after it does not say whether
  it prints or returns text. The handler and result of a `show` command keep the
  verb.
- **A helper that only changes a path returns a `Path`**, named for the path it
  gives: `relative_path(path, base)`, not `display_path` or `format_path`. The
  caller formats it as it prints, escaping or quoting it for where it lands,
  and can still join onto it.
- `_or_exit` marks a CLI helper that exits the process on failure, and only
  those.
- A Typer command function is `<command>_cmd` (`detect_faces_cmd`), so it never
  shadows a builtin or the domain function it calls (`mount`, `run`). A Typer
  sub-app is `app` in its own module, read as `<scope>.app`; it is
  `<scope>_app` only where the module does not already say which app it is.
- An option two commands share is an `Annotated` constant `<NAME>_OPTION` in one
  module.

### Name a parameter by the word its CLI option or role uses

A boolean uses the CLI option's word (`dry_run`, `force`); a negative one starts
with `skip_`. A collection is a plural noun, a mapping `<values>_by_<key>`. A
directory is `<name>_dir`, any other path `<name>_path`. An injected seam is
named for what it does (`run`, `which`, `now`), a callback `on_<event>`, a
function parameter `<role>_fn`.

**Why:** a concept keeps one name from the command line to the core.

**Not checked:** judgement.

## Errors

### Raise every error, and handle every kind a caller catches

Python has no idiom for returning an error, so a function raises every failure
in
[error-handling.md's table](../cross-cutting-concerns/error-handling.md#return-the-errors-a-caller-is-expected-to-handle-and-raise-the-rest),
domain errors included, each as an exception specific to its condition. A
caller that handles an exception handles each of its kinds: it matches on
`kind`, and ends in `case _ as unreachable: assert_never(unreachable)`, so ty
reports a kind added later that the caller does not handle. A `match` whose
every case returns needs no such case: ty reports the function falling off its
end.

**Why:** a raised error is not in the signature. Only the exhaustive match and
the docstring tell the caller what can fail, and a kind it misses falls through
to a generic message or a crash.

**Checked by:** `lint-types`. **Not checked:** judgement.

- Name the exceptions a function raises in its docstring
  ([general.md](general.md#document-every-public-module-class-and-function)).
- A result that reports problems without stopping, such as a `check_`
  function's, still returns them, as the error values below.

### Give an error a kind and its fields, and subclass what callers catch

The Python form of
[general.md › Return data from the core](general.md#return-data-from-the-core-and-render-it-in-the-external-interface):
an error value is a frozen dataclass with a `kind: StrEnum` and its fields. An
exception carries the same as attributes, and subclasses the built-in its
callers already handle (`OSError` for a failed external tool, `ValueError` for
malformed input). `__str__` stays a plain fallback; the output layer renders the
message users see.

**Why:** existing `except` clauses keep catching it, and tests assert on the
kind and fields, not the wording.

**Not checked:** judgement.

### Catch only the exceptions you handle, and chain the ones you translate

Catch the specific exception classes the handler applies to. An `except` block
that raises a more specific error raises it `from` the caught one. To add
context a caller handles, raise a more specific error from it, carrying the
context as fields. Never raise `from None`.

**Why:** a broad `except` catches bugs along with the failure it meant to catch.
`from` keeps the original error and its traceback, `from None` hides them, and
an implicit chain reads as a second bug in the handler.

**Checked by:** `lint-ruff`. **Not checked:** judgement.

- **Translate where the expected errors are known.** A helper that cannot tell
  which errors its callers expect, such as a context manager that cleans up,
  lets the error through, and the caller that expects it raises the more
  specific error.
- `add_note` adds a diagnostic to an exception that halts the command with its
  traceback. A note is a sentence, so it never carries what the external
  interface renders for an error it expects.
- ruff enforces the mechanics: `BLE001` (`except Exception`), `E722` (a bare
  `except`), `S110` and `S112` (an `except` that only passes or continues), and
  `B904` (a `raise` inside `except` without `from`).

### Never use `assert` for a check production depends on

Raise a specific exception instead. `assert` is for tests, and ruff's `S101`
flags it everywhere else.

**Why:** `python -O` removes every `assert`, so the check silently disappears.

**Checked by:** `lint-ruff`.

- To narrow a type for ty, write
  `if not isinstance(x, T): raise ...` with a specific exception.

## Resources

### Open every resource in a `with` block

Whatever has to be released (a file, a socket, a connection, a lock, a child
process, a temporary directory) is opened by a `with` statement, which releases
it on every way out of the block. Give one that is no context manager its own:
`contextlib.closing` when it has a `close()`, or a `@contextmanager` function
around `try` and `finally`. Code that uses a resource never releases it by hand.

**Why:** a `close()` written by hand is skipped by an exception, by an early
return, or by another release that fails before it. Nothing reports it: Python
often closes the object while discarding it, until something still refers to it.

**Checked by:** `lint-ruff`, `lint-setup`. **Not checked:** judgement.

- **Several resources share one `with`, or one `contextlib.ExitStack`** when
  their number varies or some are optional. Register each as soon as it is open:
  the stack releases them all, the last first, even when one release raises.

- **An object that keeps a resource open owns its release.** It builds the
  resource inside an `ExitStack`, so a failure halfway releases what was opened,
  then keeps what `pop_all()` returns:

  ```python
  @contextmanager
  def open_session(host: Host) -> Generator[Session]:
      with open_connection(host) as connection:
          yield Session(connection)


  def open_pooled(host: Host) -> Pooled:
      with ExitStack() as resources:
          agent = resources.enter_context(open_agent())
          connection = resources.enter_context(connect(host, agent))
          return Pooled(connection, resources.pop_all())
  ```

  Prefer the first form, and keep the second for an object whose life fits no
  block, such as a pooled connection. Whoever holds that object closes it in a
  `with` of its own.

- **In a `@contextmanager`, `try` starts right after the resource is open**, and
  each release has a `finally` of its own. In `finally: path.unlink();
  os.close(fd)`, the descriptor stays open when the file cannot be deleted.

- **Never rely on `__del__`** or on the garbage collector: when they run, and
  whether they do, depends on what else refers to the object.

- ruff's `SIM115` reports an `open()` outside a `with`, and
  [pytest reports the rest](../project-setup/python-tooling.md#fail-the-tests-on-a-resource-left-open)
  that a test reaches. Neither sees a bare descriptor, so wrap one at once in a
  file object, which also works with `with`:
  `with os.fdopen(os.open(path, flags), "rb", buffering=0) as lock:`.

## Imports

### Import at module level, and defer with `lazy import`

Where an import has to be deferred (an expensive module the CLI does not need
to start, or a cycle), use a module-level `lazy import` / `lazy from ... import`
(PEP 810), not an import inside a function, a `TYPE_CHECKING` block or a module
`__getattr__`.

**Why:** every dependency stays visible at the top of the module, and
import-linter and pydeps still see a lazy import as an edge, so the
module-boundary contracts keep applying.

**Checked by:** `lint-ruff`. **Not checked:** not written yet.

- A lazy import that module-level code resolves straight away loses its
  deferral; ruff's `TID255` flags it.
- An optional extra stays an in-function `try: import ... except ImportError`.
  PEP 810 forbids `lazy` inside `try`, and a lazy import would move the
  `ImportError` to the first use, outside the `except`.
- When the deferral is the point, such as a fast CLI startup, a test imports the
  entry point in a fresh interpreter and asserts the heavy modules are absent
  from `sys.modules`: nothing else notices an eager import creeping back.

## Console Output

### Print through Rich, escaping interpolated text exactly once

Print through [Rich](https://github.com/textualize/rich), which
[Typer](https://typer.tiangolo.com/) bundles. Wrap text the program did not
author (an exception message, a command's stderr, a path, a config value) in
`rich.text.Text`, or `Text.assemble` when part of the line is styled, which
keeps it apart from markup. Print a line without any styling with
`markup=False`. Escape with `rich.markup.escape` only in a formatter that
returns a markup string, which is then printed with markup on, not escaped
again.

**Why:** Rich silently drops square-bracket tags it does not recognize, so
`Hiking [private]` prints as `Hiking `; escaping twice prints the backslashes.
A `Text` needs no escaping, and `str(text)` is the plain content that a non-Rich
output, such as JSON, needs.

**Checked by:** `lint-ruff`. **Not checked:** judgement.

- Indent at the call site with `textwrap.indent`, or a small helper built on it
  ([general.md](general.md#return-data-from-the-core-and-render-it-in-the-external-interface)).
- Print through two consoles, created once and imported: one on standard
  output for the result, and `Console(stderr=True)` for everything else, as
  [cli.md › Write the result to standard output](cli.md#write-the-result-to-standard-output-and-everything-else-to-standard-error)
  asks.

### Expand `~` in the option's callback, then check and resolve the path

A path option passes `exists` and `resolve` to a callback that expands `~`,
then checks and resolves the expanded path, never to Typer. `file_okay` and
`dir_okay` stay on the Typer declaration, which names the metavar and the shell
completion from them.

**Why:** Typer checks `exists` and applies `resolve_path` to the value as typed,
before any callback sees it, so a `~` the shell left alone (after `=`, or
quoted) becomes `<cwd>/~/…`, or a missing path, as
[cli.md › Expand `~`](cli.md#expand--in-every-path-a-user-writes) warns.

**Not checked:** not written yet.

## Module Boundaries

### Change the import-linter contracts deliberately, never to let an edge through

Which package may import which is declared as
[import-linter](https://import-linter.readthedocs.io/) contracts under
`[tool.importlinter]` in `pyproject.toml`, enforced by
`iglootools repo checks lint boundaries`
([setup](../project-setup/python-tooling.md#declare-module-boundaries-as-import-linter-contracts)).
They are the Python form of
[general.md › Keep cohesion high](general.md#keep-cohesion-high-and-coupling-low-at-every-level).
When a change needs an edge a contract forbids, move the code to the layer that
may own it. Never add an `ignore_imports` entry just to make a new edge pass.

**Why:** the contracts are the source of truth for the layering, and an edge let
through once ends that.

**Not checked:** judgement.

- When the architecture itself changes, change the contracts in the same commit
  as the restructuring, with the architecture doc that explains each rule. A
  generated dependency graph only shows the edges.
- Core modules and handlers do not import `rich`, `typer` or an output module,
  as the
  [standard contracts](../project-setup/python-tooling.md#start-from-the-standard-contracts-for-the-cli-and-the-core)
  enforce, so keeping rendering out of the core is checked rather than only
  stated.
