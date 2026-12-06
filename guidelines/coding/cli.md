# Command-Line Guidelines

The rules for a command-line interface, in any language: how its commands and
options are named, what it prints and where, how it checks before acting, and
how it exits. Read it before adding or changing a command or an option, or
changing what a command prints or exits with.
[python.md](python.md) gives the Typer and Rich form of these rules, and
[general.md](general.md) the rules for the code behind the commands.

<!-- toc -->
**On this page**

- [Commands](#commands)
  - [Make the CLI navigable from its own output](#make-the-cli-navigable-from-its-own-output)
- [Options](#options)
  - [Expand `~` in every path a user writes](#expand--in-every-path-a-user-writes)
  - [Select the output format with `-o/--output`, and write a file with `-f/--file`](#select-the-output-format-with--o--output-and-write-a-file-with--f--file)
  - [Offer `--dry-run` on every command that changes data or runs long](#offer---dry-run-on-every-command-that-changes-data-or-runs-long)
- [Checks and Batches](#checks-and-batches)
  - [Provide preflight checks and troubleshooting commands](#provide-preflight-checks-and-troubleshooting-commands)
  - [Check every item of a batch before changing any](#check-every-item-of-a-batch-before-changing-any)
  - [Report every failure in a batch, apart from the skips](#report-every-failure-in-a-batch-apart-from-the-skips)
- [Errors and Exit Codes](#errors-and-exit-codes)
  - [Report errors and choose the exit code only at the CLI edge](#report-errors-and-choose-the-exit-code-only-at-the-cli-edge)
  - [Exit with 0, 1 or 2](#exit-with-0-1-or-2)
<!-- tocstop -->

## Commands

### Make the CLI navigable from its own output

Commands point to each other (`check` suggests `troubleshoot`, which suggests
`rebuild`). Paths show relative to the base directory; a suggested command uses
paths relative to the working directory.

**Why:** the user follows the output, and copies a suggested command as-is.

## Options

### Expand `~` in every path a user writes

Expand `~` in each path read from configuration or from an argument the shell
did not already expand.

**Why:** users write `~` in configuration files as they do on the command line,
and only the shell expands it there.

### Select the output format with `-o/--output`, and write a file with `-f/--file`

A command that prints a result takes `-o/--output`: `human`, the default, or
`json`. A project may add other formats, such as `csv`. `-f/--file PATH` writes
the output to that file instead of stdout.

**Why:** a script then asks every iglootools tool for JSON, or for a file, with
the same flags, and `-o` never means a format in one tool and a file in
another.

### Offer `--dry-run` on every command that changes data or runs long

`--dry-run`, or `-n`, shows what the command would do and changes nothing.

**Why:** the user sees what a destructive or slow operation would do before it
does it, and a dry run's output is never mistaken for a real run's. See
[Correctness over convenience](../philosophy.md#correctness-over-convenience).

- A line describing one action starts with `[dry-run]` and is worded
  "Would …": `[dry-run] Would mount enc`.
- A table, block or summary carries the label once, at the start of its title:
  `[dry-run] Sync results:`.
- JSON output carries `"dry_run": true`.

## Checks and Batches

### Provide preflight checks and troubleshooting commands

Check preconditions before acting wherever a failure is predictable, and print
the exact commands that fix a failure.

**Why:** an error that names its fix is resolved in seconds.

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

- **The check covers what can be known without changing anything**: each
  item's inputs exist and are valid, the configuration is complete, and the
  preconditions hold, such as a free destination, no
  [unfinished batch](general.md#mark-a-batch-in-progress-and-offer-the-command-that-recovers-it)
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

- An error the command layer does not expect is a bug: leave it uncaught, so it
  halts the command with its traceback.
- The Python helpers that exit are `_or_exit` and live in `cli/`
  ([python.md](python.md#start-a-functions-name-with-the-verb-that-says-what-the-caller-gets)).

### Exit with 0, 1 or 2

Exit 0 on success, including when there is nothing to do; 1 when the operation
or a check fails; 2 on a usage or configuration error.

**Why:** a script can tell "fix the input" from "the work failed", and 2 is what
the CLI framework already uses for a usage error, so the two agree.
