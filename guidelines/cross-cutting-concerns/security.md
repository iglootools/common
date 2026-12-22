# Security

The security rules that reach every project, whatever file a change touches:
how a secret is kept, and how a dependency is pinned. Read it before writing
code that handles a secret (a password, a token, a key), and before adding a
dependency of any kind or changing how one is pinned or updated. The
repository's own protections, such as secret scanning and its rulesets, are in
[repository.md](../project-setup/repository.md).

<!-- toc -->
**On this page**

- [Secrets](#secrets)
  - [Never store a secret in cleartext; keep it in the environment's secret store](#never-store-a-secret-in-cleartext-keep-it-in-the-environments-secret-store)
  - [Keep secrets out of logs, output and history](#keep-secrets-out-of-logs-output-and-history)
- [Supply Chain](#supply-chain)
  - [Pin or lock every dependency, and have CI assert the lock](#pin-or-lock-every-dependency-and-have-ci-assert-the-lock)
<!-- tocstop -->

## Secrets

### Never store a secret in cleartext; keep it in the environment's secret store

A tool never writes a password, token or key in cleartext: not in its code,
its configuration, a file it creates, or its output. It keeps each secret in
the store its environment provides, and its configuration holds only the
secret's name.

| Where the tool runs | Secret store |
|---|---|
| On AWS | AWS Secrets Manager, or an SSM Parameter Store `SecureString` |
| On a desktop or a laptop | the system keyring (macOS Keychain, Secret Service, Windows Credential Manager), through [keyring](https://github.com/jaraco/keyring) in Python |
| In GitHub Actions | Actions secrets, or no stored secret at all where OIDC replaces it ([pypi-publishing.md](../project-setup/pypi-publishing.md#publish-with-trusted-publishing-never-an-api-token)) |

**Why:** a cleartext secret is copied by every backup, sync and `cat` of the
file, and leaks without anything failing. A secret store encrypts it, controls
who reads it, and records and rotates access. See
[Security as a default](../philosophy.md#security-as-a-default-not-a-phase).

- Read a secret the user types at a hidden prompt, and store it at once. Never
  take one as a command-line argument: `ps` shows it to other users, and the
  shell keeps it in its history.
- An error or a log line names the secret, never its value, as
  [Keep secrets out of logs, output and history](#keep-secrets-out-of-logs-output-and-history)
  describes.
- ruff's `S105`, `S106` and `S107` flag a password written in the code.

### Keep secrets out of logs, output and history

A secret's value appears only where it is used: in the call to the service that
needs it. It never appears in a log line, an error, command output, a trace, a
test snapshot, a CI log, a commit, an issue or a pull request. Where code
handles a value that may hold one, it redacts it before the value leaves.

**Why:** logs and output are copied, kept and shared far more widely than the
secret store: to a terminal scrollback, a CI log anyone with read access can
open, a bug report, an agent's transcript. A secret that reaches one of them
has leaked, and nothing fails when it does. See
[Security as a default](../philosophy.md#security-as-a-default-not-a-phase).
Never acceptable.

- **Hold a secret in a type that hides it**, such as pydantic's `SecretStr` in
  Python, whose `repr` and `str` print `**********`. Unwrap it only in the call
  that sends it.
- **Redact what may carry one before logging it**: an `Authorization` or
  `Cookie` header, a URL's user info and its token query parameters, a
  command's arguments, a configuration dump, the environment. Name the secret,
  or print `***`, never its value or a prefix of it.
- **Pass a secret to a child process through its environment or standard
  input**, never as an argument: `ps` shows arguments to every user, and a
  failed command's error prints them. Never run `set -x` around one.
- **In GitHub Actions, keep it in a secret**, which the logs mask, and mask a
  value derived from one with `::add-mask::` before printing anything.
- **Never hand one to a tool that keeps a transcript**, a coding agent
  included: do not paste a token into a prompt, an issue or a pull request, or
  print a credentials file in an agent's session. Let the tool read it from the
  secret store, as the person would.
- **A leaked secret is rotated at once.** Deleting the line or rewriting the
  history does not undo the leak, since logs, caches and clones keep it.
- GitHub's secret scanning and push protection, which
  `iglootools repo github-settings` turns on in every repository, refuse a push
  that holds a known kind of token, and report one already pushed.

## Supply Chain

### Pin or lock every dependency, and have CI assert the lock

Pin an exact version (`mise use --pin uv@<version>`) or commit a lock file
(`uv.lock`, `mise.lock`), and fail CI when the environment would differ from it,
as
[python-tooling.md](../project-setup/python-tooling.md#assert-the-lock-in-ci-with-uv_locked1-and-in-lint-with-uv-lock---check)
does for uv.

**Why:** a lock nothing asserts drifts, and the build stops being reproducible.
See [Reproducible environments](../philosophy.md#reproducible-environments).

- Give every pin an updater: a pin nothing reads rots silently, as
  [`build-constraint-dependencies`](../project-setup/python-tooling.md#pin-the-build-backend-explicitly)
  would without its custom manager.
