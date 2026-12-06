# Yearly Maintenance

How whoever maintains the iglootools projects keeps them consistent with
common, and with the conventions their users know, once a year: what the
projects repeat moves into common, exceptions that have served their purpose
go, and the CLIs still behave as their users expect. The weekly and monthly
passes are in [weekly.md](weekly.md) and [monthly.md](monthly.md).

**Prerequisites:** the workspace synced, as
[weekly.md](weekly.md#bring-the-workspace-up-to-date) does, and a Claude Code
session opened in common's checkout for the consistency audits.

## Audit the projects against common

In common's checkout:

```text
/audit-consistency-guidelines
/audit-consistency-build
```

Fix the findings as
[usage.md](../usage.md#check-the-projects-against-common) describes. A
`PROMOTE` lands in common, gets released and adopted everywhere, and only then
leaves each project.

## Retire the exceptions that no longer hold

Each exception in a project's `docs/guidelines.md` names what retires it, and
each ADR what would supersede it:

```bash
grep -rn -A1 'Retires when' */docs
grep -n '^## ADR-' */docs/architecture-decision-record.md
```

For each one, check the condition. Remove an exception that is met, and write
an ADR that supersedes a decision that no longer holds.

## Review the CLIs against open-source conventions

For each project that ships a command (nbkp, photree, the `iglootools`
command), read its generated `docs/cli-reference.md` against
[clig.dev](https://clig.dev/) and the
[GNU option conventions](https://www.gnu.org/prep/standards/html_node/Command_002dLine-Interfaces.html):

- the usual short and long names mean the usual thing: `-h/--help`,
  `--version`, `-n/--dry-run`, `-v/--verbose`, `-q/--quiet`, `-f/--force`,
  `-o/--output`;
- output for machines (`--json`) is on stdout, and messages are on stderr;
- exit codes are documented, and `NO_COLOR` is honoured;
- a destructive command asks, or needs `--force`, when run at a terminal.

nbkp and photree each keep CLI conventions in `docs/guidelines/cli.md`: what
both agree on is a `PROMOTE` candidate for common.

## Move the Python version

CPython ships a new minor release every October. Raise each project's
`requires-python` ceiling to allow it once its dependencies support it, and
raise the floor past any version at its end of life
([devguide.python.org/versions](https://devguide.python.org/versions/)).

## Check the credentials and the repository settings

- Rotate or renew every credential that expires: fine-grained tokens, the
  GitHub App keys behind the organization secrets, and anything the
  `## GitHub Config` sections name.
- Check every repository's shared settings with
  `uv run --no-sync iglootools workspace github-settings -n`, and apply the
  ones that drifted without `-n`. Then run the commands each project's
  `## GitHub Config` gives for its own settings.

## Rerun the tutorials

Follow nbkp's `docs/tutorial.md` end to end, as
[writing.md](../../guidelines/documentation/writing.md#follow-one-realistic-path-end-to-end)
asks, and fix the first step that no longer works.
