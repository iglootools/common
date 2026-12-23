# Command-Line Guidelines

The rules for a command-line interface, in any language: how its commands and
options are named, what it prints and where, how it checks before acting, and
how it exits. Read it before adding or changing a command or an option, or
changing what a command prints or exits with.
[python.md](python.md) gives the Typer and Rich form of these rules, and
[general.md](general.md) the rules for the code behind the commands.

<!-- toc -->
**On this page**

- [Layers](#layers)
  - [Split a command into its CLI, a handler and the core](#split-a-command-into-its-cli-a-handler-and-the-core)
- [Commands](#commands)
  - [Make the CLI navigable from its own output](#make-the-cli-navigable-from-its-own-output)
  - [Give the same operation the same verb in every command group](#give-the-same-operation-the-same-verb-in-every-command-group)
- [Options](#options)
  - [Declare an option several commands share once, with the same flags everywhere](#declare-an-option-several-commands-share-once-with-the-same-flags-everywhere)
  - [Expand `~` in every path a user writes](#expand--in-every-path-a-user-writes)
  - [Select the output format with `-o/--output`, and write a file with `-f/--file`](#select-the-output-format-with--o--output-and-write-a-file-with--f--file)
  - [Offer `--dry-run` on every command that changes data or runs long](#offer---dry-run-on-every-command-that-changes-data-or-runs-long)
- [Output](#output)
  - [Write the result to standard output, and everything else to standard error](#write-the-result-to-standard-output-and-everything-else-to-standard-error)
  - [Mark each result with the symbol of its outcome](#mark-each-result-with-the-symbol-of-its-outcome)
  - [Report progress from the core through callbacks, and draw it at the edge](#report-progress-from-the-core-through-callbacks-and-draw-it-at-the-edge)
- [Checks and Batches](#checks-and-batches)
  - [Provide preflight checks and troubleshooting commands](#provide-preflight-checks-and-troubleshooting-commands)
  - [Check every item of a batch before changing any](#check-every-item-of-a-batch-before-changing-any)
  - [Report every failure in a batch, apart from the skips](#report-every-failure-in-a-batch-apart-from-the-skips)
- [Errors and Exit Codes](#errors-and-exit-codes)
  - [Report errors and choose the exit code only at the CLI edge](#report-errors-and-choose-the-exit-code-only-at-the-cli-edge)
  - [Exit with 0, 1 or 2](#exit-with-0-1-or-2)
<!-- tocstop -->

## Layers

### Split a command into its CLI, a handler and the core

A command runs through four layers, each importing only those below it:

| Layer | Holds | Does |
|---|---|---|
| CLI | the commands, the output modules, the shared CLI helpers | parses arguments, reads ambient state, prompts, words and prints every output, picks the exit code |
| Handler | one function per use case | opens and closes sessions, locks and connections; loads configuration from the path the CLI resolved; [checks the batch](#check-every-item-of-a-batch-before-changing-any); gets the [plan](general.md#decide-a-plan-then-carry-it-out) and carries it out; sends progress events; returns the result |
| Core effects | executors and stores on the domain's data | one step each, returning a typed result or raising a typed error |
| Core decisions | deciders, models, parsing | no input or output at all |

**Why:** the handler is the use case without its presentation, so another
command, the recovery command and a test call it as they find it. Every
sentence lives in the CLI, where rewording it breaks nothing else.

**Checked by:** `lint-boundaries`.

**Not checked:** it takes judgement: which commands need a handler, and whether
a handler words nothing, is a reading of the code; the contracts keep
presentation out.

- **The CLI and the handler are both the edge**: a handler reads configuration
  as
  [general.md › Pass the clock, the environment and configuration in](general.md#pass-the-clock-the-environment-and-configuration-in)
  lets the entry point do, but words nothing, prints nothing and never exits.
  Only the CLI imports an output module.
- **A command that changes data or takes several steps has a handler.** A
  read-only command of one step, such as a listing, may call the core from the
  CLI.
- **`--dry-run` reaches the handler**, which returns the plan without carrying
  it out.
- **A report the command writes to a file is output**, such as a worksheet or
  a log of the run: the CLI writes it, as it does for `-f`. A file that is the
  operation's product, such as a page or a generated script, is data: a step of
  the plan writes it, and its text is content, not presentation.
- **A one-command script has the same layers**: its entry point and output
  module are the CLI, and the function that runs the work is the handler.
- **A project with a flat layout**, one module per command group rather than a
  package with `cli/`, keeps each handler as a function of the group's core
  module, with the same shape. The import contracts still keep presentation out
  of it.
- The Python form, with the names and the import contracts, is
  [python.md › Name a package after its domain slice](python.md#name-a-package-after-its-domain-slice-and-its-layers-by-fixed-names).

## Commands

### Make the CLI navigable from its own output

Commands point to each other (`check` suggests `troubleshoot`, which suggests
`rebuild`). Paths show relative to the base directory; a suggested command uses
paths relative to the working directory.

**Why:** the user follows the output, and copies a suggested command as-is.

**Not checked:** it takes judgement: which command to suggest after an output is
a reading of the command's use.

- **Quote a suggested command in single quotes, with every flag it needs**, so
  the user copies it as printed:
  `Run 'photree gallery fix --id' to generate missing album IDs.`

### Give the same operation the same verb in every command group

Group commands by the kind of thing they act on, and name an operation the
groups share with the same verb in each: `check`, `fix`, `show`, `list`, `init`.

**Why:** a user who knows an operation for one kind of thing knows it for the
others, and a new group reuses the verbs before inventing its own.

**Not checked:** it takes judgement: whether two commands do the same operation
is a reading of what each one does.

- photree checks an album, a batch of albums and a gallery with `album check`,
  `albums check` and `gallery check`; iglootools lints a repository and a
  workspace with `repo lint` and `workspace lint`.

## Options

### Declare an option several commands share once, with the same flags everywhere

An option two commands share has one declaration, its long name, short form and
help, which both use. A long name always takes the same short form, in every
command.

**Why:** copies of an option drift apart, and a user's habits and scripts carry
from one command to the next only when the flag means the same thing in each.

**Not checked:** a check is not written yet: it would compare the `typer.Option`
declarations of each long name across the CLI modules.

- The Python form is the `<NAME>_OPTION` constant
  [python.md](python.md#start-a-functions-name-with-the-verb-that-says-what-the-caller-gets)
  names.

### Expand `~` in every path a user writes

Expand `~` in each path read from configuration or from an argument the shell
did not already expand.

**Why:** users write `~` in configuration files as they do on the command line,
and only the shell expands it there.

**Not checked:** it takes judgement: which strings are paths a user wrote is a
reading of where each value comes from.

- The Python form is
  [python.md › Expand `~` in the option's callback, then check and resolve the path](python.md#expand--in-the-options-callback-then-check-and-resolve-the-path).

### Select the output format with `-o/--output`, and write a file with `-f/--file`

A command that prints a result takes `-o/--output`: `human`, the default, or
`json`. A project may add other formats, such as `csv`. `-f/--file PATH` writes
the output to that file instead of stdout.

**Why:** a script then asks every iglootools tool for JSON, or for a file, with
the same flags, and `-o` never means a format in one tool and a file in
another.

**Checked by:** `lint-python` (`output-option`).

- **A format meant for a program (`json`, `csv`) writes only the data** to
  standard output. A message such as "No albums found" goes to standard error,
  and CSV starts with its header row.
- **An unknown format is a usage error**, never rendered as `human`.

### Offer `--dry-run` on every command that changes data or runs long

`--dry-run`, or `-n`, shows what the command would do and changes nothing.

**Why:** the user sees what a destructive or slow operation would do before it
does it, and a dry run's output is never mistaken for a real run's. See
[Correctness over convenience](../philosophy.md#correctness-over-convenience).

**Not checked:** it takes judgement: which commands change data or run long, and
how their output is labelled, is a reading of each command.

- A line describing one action starts with `[dry-run]` and is worded
  "Would …": `[dry-run] Would mount enc`.
- A table, block or summary carries the label once, at the start of its title:
  `[dry-run] Sync results:`.
- JSON output carries `"dry_run": true`.
- JSON whose result is a list wraps it in a dry run:
  `{"dry_run": true, "results": [...]}`.
- Another program's output, such as `rsync --dry-run`'s, is printed as that
  program wrote it; the label goes on the tool's own title.
- One helper builds the label, so it reads the same in every command.
- The output renders the plan the handler returned
  ([general.md › Decide a plan](general.md#decide-a-plan-then-carry-it-out)),
  never steps the CLI works out again.

## Output

### Write the result to standard output, and everything else to standard error

The result a command was asked for (a report, a listing, JSON) goes to standard
output. Errors, warnings, progress and diagnostics go to standard error.

**Why:** output that is piped or redirected then holds the result alone, and an
error still reaches the terminal.

**Not checked:** it takes judgement: which lines are the result and which are
diagnostics is a reading of each command.

- **Draw progress only on a terminal**, and on standard error, so a piped
  listing starts with the listing itself. A bar or a spinner redraws itself, so
  it needs a terminal. A plain line that says what was done, such as one per
  page written, is a log of the run: it goes to standard error whether or not
  that is a terminal.

### Mark each result with the symbol of its outcome

Start the line for a result with the symbol of its outcome, in its colour, and
give each symbol that meaning in every command:

| Outcome | Symbol | Colour |
|---|---|---|
| success | `✓` | green |
| success with warnings | `⚠` | orange |
| failure | `✗` | red |
| skipped | `–` | dim |

**Why:** a user scans a long run for one symbol. The colour alone is lost when
the output is not a terminal, or on a reader who cannot tell the colours apart.

**Not checked:** it takes judgement: which printed lines are results, and their
outcome, is a reading of each command.

- iglootools' are `Mark` and `marked()` in `iglootools.cliwiring`.

### Report progress from the core through callbacks, and draw it at the edge

A long operation reports its progress by calling the callbacks it is given
(`on_start`, `on_end`), and the CLI passes the ones that draw it. A callback
receives values (the step, the item, the outcome's kind), never a finished
sentence.

**Why:** the core stays free of the terminal, as
[general.md › Return data from the core](general.md#return-data-from-the-core-and-render-it-at-the-edge)
asks, so the same operation serves several commands, and is tested without a
CLI runner.

**Checked by:** `lint-boundaries`.

**Not checked:** it takes judgement: whether a callback receives values or a
sentence is a reading of the code; the contracts keep only Rich out.

## Checks and Batches

### Provide preflight checks and troubleshooting commands

Check preconditions before acting wherever a failure is predictable, and print
the exact commands that fix a failure.

**Why:** an error that names its fix is resolved in seconds.

**Not checked:** it takes judgement: which failures are predictable, and which
command fixes each, is a reading of the tool.

- Declare each external program the tool runs in one module, with what it is
  for and how to install it, and check for it once per run, before the first
  change, not once per item.

### Check every item of a batch before changing any

A command that works on many items (albums, files, repositories) first checks
all of them, and changes nothing when any check fails: it reports every failed
check, not only the first, and exits 1.

**Why:** a batch that stops at its tenth item leaves nine changed and the rest
not, and the user has to work out which before running it again. Checked up
front, a bad item costs nothing.

**Not checked:** it takes judgement: what can be checked before the work starts
is a reading of each batch command.

- **The check covers what can be known without changing anything**: each
  item's inputs exist and are valid, the configuration is complete, and the
  preconditions hold, such as a free destination, no
  [unfinished batch](../cross-cutting-concerns/resilience.md#mark-a-batch-in-progress-and-offer-the-command-that-recovers-it)
  in the way, and the programs and credentials it needs
  ([above](#provide-preflight-checks-and-troubleshooting-commands)).
- **What can only fail during the work**, such as a full disk or a refused
  push, is reported as it happens
  ([next rule](#report-every-failure-in-a-batch-apart-from-the-skips)).
- **A dry run runs the same check**, reports the same failures and exits the
  same way, so it tells whether the real run would start.
- `iglootools workspace adopt-common` checks every project before it changes
  any.

### Report every failure in a batch, apart from the skips

Print each item that failed, with its reason, count failures separately from
skipped items, and exit non-zero if any item failed.

**Why:** a failure counted as a skip, or summed into a total, reads as success
in a script and on the screen alike.

**Not checked:** it takes judgement: whether failures and skips are told apart
is a reading of each batch command.

- This covers the failures the
  [up-front check](#check-every-item-of-a-batch-before-changing-any) could not
  foresee.

## Errors and Exit Codes

### Report errors and choose the exit code only at the CLI edge

The command layer catches the errors the core raises or returns, renders each
one as a message, and exits with the code
[Exit with 0, 1 or 2](#exit-with-0-1-or-2) gives. The core never prints an
error or exits the process.

**Why:** the core stays usable from another command, a test or a library, and
every error reaches the user worded and coded the same way.

**Checked by:** `lint-boundaries`.

**Not checked:** it takes judgement: which errors a command expects is a reading
of the code, and the contracts do not see `sys.exit` in the core.

- **One function renders the errors every command can meet**, such as invalid
  configuration, a held lock or a missing program, and picks their exit code. A
  command catches only the errors of its own operation.
- **A failure of the outside world that the operation can meet is expected**,
  such as an unreachable host, a refused connection or a missing file. The code
  that meets it raises a typed error, which the CLI renders without a
  traceback.
- An error the command layer does not expect is a bug: leave it uncaught, so it
  halts the command with its traceback.
- The Python helpers that exit are `_or_exit` and live in `cli/`
  ([python.md](python.md#start-a-functions-name-with-the-verb-that-says-what-the-caller-gets)).

### Exit with 0, 1 or 2

Exit 0 on success, including when there is nothing to do; 1 when the operation
or a check fails; 2 on a usage or configuration error.

**Why:** a script can tell "fix the input" from "the work failed", and 2 is what
the CLI framework already uses for a usage error, so the two agree.

**Checked by:** `lint-python` (`exit-code`).

- **A usage error is about the command line alone**: the same invocation fails
  whatever is on disk, such as two options that exclude each other, a command
  given nothing to do, or an option value the tool validates itself.
- **An error that depends on the data, a file or the system exits 1**, even
  when it names an option.
