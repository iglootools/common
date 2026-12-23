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
  - [Pin every dependency to its content, and have CI assert the pin](#pin-every-dependency-to-its-content-and-have-ci-assert-the-pin)
  - [Hold every update until its release is 14 days old](#hold-every-update-until-its-release-is-14-days-old)
- [Rationale](#rationale)
  - [Pin every dependency to its content, and have CI assert the pin](#pin-every-dependency-to-its-content-and-have-ci-assert-the-pin-1)
  - [Hold every update until its release is 14 days old](#hold-every-update-until-its-release-is-14-days-old-1)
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

**Checked by:** `lint-github-actions`, `lint-ruff`.

**Not checked:** where a tool stores a secret at run time takes judgement; the
checks see only one written in the code or in `dependabot.yml`.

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

**Checked by:** `lint-github-actions`.

**Not checked:** what a log line, an error or a transcript may carry takes
judgement; arbitre sees only a secret a workflow parses with `fromJSON()`.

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

### Pin every dependency to its content, and have CI assert the pin

Every dependency that a build, a test run, CI or a release fetches is pinned to
an exact version and checked against a hash of its content: a lock file that
records hashes, a commit SHA, an image digest. CI fails when what it would
install differs from the pin. A version range, a tag or a branch alone is not a
pin.

**Why:** a version, a tag or a branch names whatever the registry serves under
it today. A compromised maintainer account, registry or tag can point it at new
code, which then runs in every build with no diff to review. A hash names the
bytes that were reviewed, and nothing can change them silently. Never
acceptable for what CI or a release runs.
[Rationale](#pin-every-dependency-to-its-content-and-have-ci-assert-the-pin-1)

**Checked by:** `lint-github-actions`, `lint-lock-build`, `lint-lock-mise`,
`lint-lock-uv`, `lint-setup`.

**Not checked:** a new kind of dependency, and an updater for every pin, take a
reader: each check holds only the kind of pin it knows.

- Each kind of dependency is pinned by the rule that implements this one:

  | Dependency | Pinned by | Rule |
  |---|---|---|
  | Python packages, and the `iglootools` command | `uv.lock`, whose hashes every `uv sync` checks; `UV_LOCKED=1` in CI | [python-tooling.md › Assert the lock](../project-setup/python-tooling.md#assert-the-lock-in-ci-with-uv_locked1-and-in-lint-with-uv-lock---check) |
  | Python build dependencies | `build-constraints.txt`, which the published build requires with `--require-hashes`; the editable install by version only (below) | [python-tooling.md › Check the published build's backend against hashes](../project-setup/python-tooling.md#check-the-published-builds-backend-against-hashes) |
  | JavaScript packages | `pnpm-lock.yaml`, whose integrity hashes every `pnpm install` checks; `lint-lock-pnpm`, and pnpm's `--frozen-lockfile`, its default in CI | [mise.md › Regenerate every lock](../project-setup/mise.md#regenerate-every-lock-with-the-lock-tasks) |
  | Tools mise installs | `mise.lock`, with a checksum per platform | [mise.md › Check `mise.lock` in a scratch copy](../project-setup/mise.md#check-miselock-in-a-scratch-copy) |
  | Container images | a digest, with the tag in front | [containers.md › Pin every image by digest](../project-setup/containers.md#pin-every-image-by-digest-with-its-tag-in-front) |
  | GitHub Actions | a commit SHA | [workflows.md › Pin every action to a commit SHA](../project-setup/workflows.md#pin-every-action-to-a-commit-sha-with-the-tag-in-a-trailing-comment) |
  | Shared workflows | the commit a `v*` tag names | [shared-workflows.md › Pin `uses:`](../project-setup/shared-workflows.md#pin-uses-to-the-commit-a-v-tag-names) |
  | Shared Renovate presets | a release tag of common, which its ruleset keeps from moving | [dependency-automation.md › Extend the shared Renovate presets](../project-setup/dependency-automation.md#extend-the-shared-renovate-presets), [repository.md › Protect release tags](../project-setup/repository.md#protect-the-default-branch-and-release-tags) |

- **Give every pin an updater**: a pin nothing reads rots silently, as
  [`build-constraint-dependencies`](../project-setup/python-tooling.md#pin-the-build-backend-explicitly)
  would without its custom manager. A pin that rots is soon bypassed by hand.

- **A new kind of dependency gets its pin before it merges**, and a row here.

- **Two pins are versions, each checked another way**:
  - The mise binary CI installs, through
    [jdx/mise-action's `version:`](../project-setup/workflows.md#pin-the-mise-version-in-every-jdxmise-action-step-under-a--renovate-marker).
    The action checks the download against the checksums mise signs with
    minisign, so a swapped binary fails without mise's key. Its `sha256:`
    input would pin the content, but it takes the hash of the extracted
    binary, which no release publishes and no updater computes.
  - The build backend of the editable install `uv sync` makes, through
    [`build-constraint-dependencies`](../project-setup/python-tooling.md#pin-the-build-backend-explicitly),
    which uv cannot check against hashes. Locking the backend in a
    dependency group, with `no-build-isolation-package`, needs a two-step
    `uv sync`, and breaks `uv lock` wherever the backend is not installed yet,
    Renovate's runner included, since the project's version is computed by
    the backend. The published build is checked against hashes, which is what
    reaches users.

### Hold every update until its release is 14 days old

Take a new release of a dependency only once it has been public for 14 days,
whoever makes the update: Renovate, or a person running `uv add` or
`mise use`. A security fix for a published advisory is the exception, and goes
in at once.

**Why:** a malicious release is usually found and pulled within days of its
publication, and a broken one fixed. Waiting lets the rest of the ecosystem find
it first, at the cost of a fortnight's delay on features nobody urgently needs.
[Rationale](#hold-every-update-until-its-release-is-14-days-old-1)

**Checked by:** `lint-setup`.

**Not checked:** it takes judgement whether an update fixes a published
advisory, and so skips the hold.

- Each update path holds by the rule that implements this one:

  | Update made by | Held by | Rule |
  |---|---|---|
  | Renovate | `minimumReleaseAge`; Dependabot opens security updates at once | [dependency-automation.md › Split Renovate and Dependabot](../project-setup/dependency-automation.md#split-renovate-and-dependabot-by-job-not-by-ecosystem) |
  | a person, through uv | `exclude-newer` | [python-tooling.md › Hold uv's resolution](../project-setup/python-tooling.md#hold-uvs-resolution-14-days-with-exclude-newer) |
  | a person, through mise | `minimum_release_age` | [mise.md › Hold mise's version resolution](../project-setup/mise.md#hold-mises-version-resolution-14-days-with-minimum_release_age) |
  | a person or a lock refresh, through pnpm | `minimumReleaseAge`, which also checks the packages already locked | [pnpm.md › Hold pnpm's resolution](../project-setup/pnpm.md#hold-pnpms-resolution-14-days-with-minimumreleaseage) |

- **An exception names its release and its end**: the package alone, a comment
  saying why, and the date the release turns 14 days old, when the exception
  is removed. `iglootools repo lint-setup` reports a uv exception past that
  date.

- **iglootools' own releases skip the hold when adopted**: `adopt-common`
  moves every project to a release of common as soon as it is cut
  ([workflow.md](../coding/workflow.md#adopt-each-release-of-common-in-every-project-as-soon-as-it-is-cut)).
  Its changes were reviewed in common, and its tags cannot move.

## Rationale

### Pin every dependency to its content, and have CI assert the pin

Attacks on the supply chain rarely break into a project. They change what the
project downloads: a new or hijacked maintainer account publishes a new version
(event-stream in 2018, ua-parser-js in 2021), a tag of a popular action is moved
to a commit that exfiltrates secrets (tj-actions/changed-files, 2025), an image
is pushed again under the same tag. Each of these reaches every project that
names the dependency by version or tag, on its next build, and none of them
shows in a diff. A pin by content turns each into a failed hash check, and a
lock asserted in CI keeps a runner from quietly resolving something newer.

### Hold every update until its release is 14 days old

Most malicious releases are found within days, by scanners or by the projects
that take updates at once, and the registry then removes them. A project that
waits two weeks takes almost none of them. The hold costs little: an update
that matters sooner is a security fix, which the exception covers, and a
project that wants a feature earlier can make an exception for that one
package, as the rules that implement the hold describe.
