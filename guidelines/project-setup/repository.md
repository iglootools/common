# Repository Conventions

What every iglootools repository carries, whatever its language: the committed
`.gitignore`, the shared GitHub settings, the rulesets, and the organization's
code of conduct and security policy. Read it when creating a repository, editing
`.gitignore`, changing a ruleset or a repository setting, or changing
`iglootools repo github-settings apply`.

<!-- toc -->
**On this page**

- [List what every project ignores in the committed `.gitignore`](#list-what-every-project-ignores-in-the-committed-gitignore)
- [Apply the shared GitHub settings with iglootools](#apply-the-shared-github-settings-with-iglootools)
- [Merge pull requests with a merge commit](#merge-pull-requests-with-a-merge-commit)
- [Protect the default branch and release tags](#protect-the-default-branch-and-release-tags)
- [Keep the default workflow token read-only, and unable to approve](#keep-the-default-workflow-token-read-only-and-unable-to-approve)
- [Make each published image public, and list it](#make-each-published-image-public-and-list-it)
- [Inherit the code of conduct and security policy from the organization](#inherit-the-code-of-conduct-and-security-policy-from-the-organization)
<!-- tocstop -->

## List what every project ignores in the committed `.gitignore`

List these in the committed `.gitignore`, not in `.git/info/exclude` or a
personal `core.excludesfile`:

| Entry | Where | What it is |
|---|---|---|
| `.DS_Store` | every project | macOS folder settings |
| `.iglootools/` | every project | output of the iglootools tools and plugin |
| `.claude/worktrees/` | every project | the worktrees Claude Code creates for agents |
| `.claude/settings.local.json` | every project | one person's Claude Code settings |
| `mise.local.toml` | every project | one person's mise settings and tasks |
| `.venv/` | where there is a `uv.lock` | the environment uv builds |
| `__pycache__/` | a Python project | Python bytecode |
| `.vscode/mise-tools/` | where `.vscode/settings.json` is committed | links to one machine's tools ([ide.md](ide.md#never-let-hverlinmise-vscode-write-vscodesettingsjson)) |

**Why:** `.git/info/exclude` and a personal excludes file are not shared on
clone, so an entry there covers whoever added it and nobody else. hatchling
reads only `.gitignore` when selecting files to package, so a `.DS_Store`
ignored only locally gets published inside the wheel.

**Checked by:** `lint-setup`.

- `iglootools repo setup lint --fix` adds the missing entries, and so does
  adopting a release of common.
- `.claude/worktrees/` holds full checkouts of other branches. Where it is not
  ignored, one leftover worktree makes the main checkout look changed, and
  `iglootools workspace checkouts sync` leaves `main` behind. Claude Code may
  add the entry to `.git/info/exclude` itself, which hides the gap on that
  machine only.
- Leave out the caches of ruff, pytest, import-linter and rumdl: each writes a
  `.gitignore` of its own inside its directory.
- `.iglootools/` is the one directory iglootools tools and the plugin write
  generated output to, such as the audit reports under `.iglootools/audits/`
  ([audit.md](../review/audit.md#the-report)). Ignored as a whole, it needs no
  new entry for a new kind of output.
- Nothing in `.iglootools/` is ever committed. A file a project should commit,
  such as a tool's settings, belongs somewhere else, so the directory never
  mixes generated and committed files.

## Apply the shared GitHub settings with iglootools

Set every repository's shared GitHub settings with
`iglootools repo github-settings apply`, and check them with `-n`, which changes
nothing and fails when a setting differs:

```bash
uv run --no-sync iglootools repo github-settings apply -n   # what differs
uv run --no-sync iglootools repo github-settings apply      # set it
```

**Why:** these settings live in no file, so nothing reviews them, and commands
copied into each project's docs are run once and then drift unnoticed. Defined
once in `iglootools`, the settings are the same everywhere, and a check says
when one has drifted.

**Not checked:** outside the repository.

- **What it sets**, each explained in the rule that sets it: the
  [two rulesets](#protect-the-default-branch-and-release-tags),
  [Dependabot alerts and security updates](dependency-automation.md#turn-on-the-dependency-graph-alerts-and-security-updates),
  [private vulnerability reporting](#inherit-the-code-of-conduct-and-security-policy-from-the-organization),
  [secret scanning and push protection](../cross-cutting-concerns/security.md#keep-secrets-out-of-logs-output-and-history),
  and the
  [read-only workflow token](#keep-the-default-workflow-token-read-only-and-unable-to-approve).
- **What it only checks**, being set up by hand once: that the
  [Renovate lock secrets](shared-workflows.md#push-the-regenerated-lock-as-the-iglootools-github-app)
  reach the repository where it regenerates `mise.lock`, that the
  [images it publishes are public](#make-each-published-image-public-and-list-it),
  and that the organization's Renovate apps are installed on every repository.
- **What differs between repositories is read from the repository**, on its
  default branch, so a change takes effect once it merges: the jobs
  `preflight.yml` has decide the required checks, a private repository on the
  free plan has no rulesets and no private vulnerability reporting, and the
  release tag prefixes and the published images come from
  `[tool.iglootools.github]`
  ([iglootools-cli.md](iglootools-cli.md#configure-it-in-tooliglootools-only-where-the-defaults-do-not-fit)).
  Applying a change before it merges undoes it, so the command warns when a fix
  would stop protecting a branch or tag.
- **`--audit` prints the `gh api` commands the fixes are**, in order, and
  changes nothing, as `-n` does. Use it to read what applying would send, or to
  run the commands yourself.
- **It needs admin on the repository.**
  `iglootools workspace github-settings apply` does every repository of the
  organization, reading them all before changing any.
- **Record the command, not the settings**, in the project's docs, as
  [continuous-integration.md](../documentation/documents/continuous-integration.md#record-repository-settings-as-commands-in-one-place)
  describes.
- **A project that needs a setting of its own** gets it through the command,
  never by hand, as
  [iglootools-cli.md › Teach iglootools a project's difference](iglootools-cli.md#teach-iglootools-a-projects-difference-instead-of-working-around-it)
  describes.

## Merge pull requests with a merge commit

The default-branch ruleset allows only merge commits
(`allowed_merge_methods: ["merge"]`). The reasons are in
[git.md › Merge with a merge commit, not a squash merge or a rebase merge](../coding/git.md#merge-with-a-merge-commit-not-a-squash-merge-or-a-rebase-merge).

**Why:** the ruleset makes the choice once per repository, not whoever merges
each pull request.

**Not checked:** outside the repository.

- A project with a real reason to differ, such as a branch whose commits are
  throwaway by design, documents it in its `docs/guidelines.md` and adds the
  method to its ruleset.

## Protect the default branch and release tags

Every repository carries two rulesets: one on the default branch, one on release
tags. Use rulesets, not branch protection.

**Why:** a change reaches `main` only through a green pull request, and a
published version keeps pointing at the commit it was published from: the plugin
installs by tag, consumers pin shared workflows by the commit a `v*` tag names,
and package versions are derived from tags. Rulesets cover tags as well as
branches and are readable through the API.

**Not checked:** outside the repository.

**The default branch**: no deletion, no force-push, changes only through a pull
request merged with a merge commit, and the `preflight` job green first, with
the `build` job too in a project that builds a package.
`iglootools repo github-settings apply`
[applies it](#apply-the-shared-github-settings-with-iglootools), requiring each
of the two jobs that the default branch's `preflight.yml` has.

- `~DEFAULT_BRANCH`, not `refs/heads/main`, so a rename does not leave the
  ruleset guarding a branch that no longer exists.

- `required_approving_review_count: 0`: the rule is that changes go through a
  pull request, where CI runs and the change is recorded, not that a second
  person approves, which a single-maintainer project cannot satisfy. Raise it
  when a project has more than one maintainer.

- `preflight` is the job that runs `iglootools repo checks preflight`, named
  after its command
  ([workflows.md](workflows.md#name-each-job-after-the-command-it-runs)). It
  must run on every pull request: a workflow with `paths` filters never reports
  on a docs-only change, and the required check then blocks it forever.

- `build` is required beside `preflight`, unless `preflight` is a job that
  waits on the others and lists `build` among them: either way, a package that
  no longer builds blocks the merge. Require it only once the job runs on the
  default branch, or every open pull request waits on a check that never
  reports.
  A repository whose `preflight.yml` has neither job gets no
  `required_status_checks` rule.

- `integration_id: 15368` is GitHub Actions, so a status of the same name from
  any other app does not satisfy the check.

- `strict_required_status_checks_policy: false`: requiring branches to be up to
  date makes every Renovate pull request rebase after each merge, for little
  safety where `main` is tested again on push.

- **Rename a required job in this order**: open the pull request that renames
  it, let its CI pass under the new name, then point the ruleset at the new name
  and merge. Switched earlier, the ruleset waits on a check the renamed job
  never reports; switched later, `main` requires a check nothing reports. Other
  open pull requests wait until they are rebased. `repo github-settings apply`
  reads the jobs from the default branch, so it cannot make this switch before
  the merge: switch the live ruleset with the commands below, and once the
  rename has merged, `repo github-settings apply -n` reports the ruleset in
  place.

  ```bash
  id=$(gh api repos/<owner>/<repo>/rulesets -q '.[] | select(.name=="main") | .id')
  gh api "repos/<owner>/<repo>/rulesets/$id" \
    | jq '{name, target, enforcement, conditions, bypass_actors, rules: [.rules[]
          | if .type == "required_status_checks"
            then .parameters.required_status_checks[0].context = "<new check>"
            else . end]}' \
    | gh api --method PUT "repos/<owner>/<repo>/rulesets/$id" --input -
  ```

**Release tags**: no deletion and no update, of every tag under the prefixes
`release-tag-prefixes` lists, `v` by default (common adds `iglootools--v`).

- Creation stays allowed, which is what lets a release workflow push a new tag
  with `GITHUB_TOKEN`.

**Verify the effect, not the configuration.** A ruleset can be `active` and
govern nothing: an empty `include` list matches no ref, and the UI shows it as
enabled all the same. Ask GitHub which rules apply:

```bash
gh api repos/<owner>/<repo>/rules/branches/main -q '[.[].type]'
# expect: ["deletion","non_fast_forward","pull_request","required_status_checks"]
```

There is no equivalent endpoint for tags, so read the tag ruleset's
`conditions.ref_name.include` back and check it names the project's tag
prefixes.

**Private repositories on a free plan cannot have rulesets.** GitHub offers them
on private repositories only with a paid plan, and `repo github-settings apply`
reports them unavailable there. Record that as a documented exception in the
project's `docs/guidelines.md`, retired when the organization moves to a paid
plan or the repository becomes public.

## Keep the default workflow token read-only, and unable to approve

Set the repository's default `GITHUB_TOKEN` permissions to read, and keep GitHub
Actions from approving pull requests. `iglootools repo github-settings apply`
[sets both](#apply-the-shared-github-settings-with-iglootools).

**Why:** every job already declares the permissions it needs
([workflows.md](workflows.md#declare-permissions-on-every-job-at-least-privilege)),
so neither setting changes what a workflow can do. They are the floor for a job
that forgets to: older repositories default to read-write, so the omission goes
unnoticed there. A workflow that can approve pull requests can approve its own,
which no review then stands between.

**Not checked:** outside the repository.

- An organization policy overrides both. When `-n` still reports the token
  after a run, check `gh api orgs/<owner>/actions/permissions/workflow`, which
  needs an organization owner.

## Make each published image public, and list it

A project that publishes a container image for its users to `ghcr.io` names it
in `pyproject.toml`, without the registry, the owner or the tag:

```toml
[tool.iglootools.github]
public-images = ["nbkp-demo"]
```

Right after the image is first published, make it public on GitHub's website:

1. Once per organization, allow public packages: **Settings** → **Packages** →
   **Package creation** → **Public**. Until then, GitHub does not let anyone
   choose the next step.
2. Once per image, in the package's settings: **Danger Zone** → **Change
   visibility** → **Public**. It applies to every version, later ones included,
   and cannot be undone.

`iglootools repo github-settings apply` then
[checks it](#apply-the-shared-github-settings-with-iglootools), and prints the
links to both pages when an image is not public.

**Why:** GitHub creates an image private, even when a public repository's
workflow publishes it. That workflow passes, and so does every `docker pull` of
someone logged in with access, while users are refused.

**Not checked:** outside the repository.

- **These steps are by hand because GitHub's API has no call for them**: neither
  REST nor GraphQL changes a package's visibility, or reads what the
  organization allows. Have `repo github-settings apply` do it once one does.
- **The check asks the registry without logging in**, as a user's `docker pull`
  does, so it needs no extra permission. It cannot tell a private image from one
  that was never published, and it fails on both.
- **Nothing reports an image missing from the list**, so add it in the change
  that adds the workflow publishing it.

## Inherit the code of conduct and security policy from the organization

The code of conduct and the security policy live once, in the public
[iglootools/.github](https://github.com/iglootools/.github) repository, and
GitHub applies them to every repository with no file of its own. Do not copy
either into a project; link to them from its `CONTRIBUTING.md`.

**Why:** a copy overrides the organization's file for that repository, so a
later change to the shared one silently stops reaching it.

**Checked by:** `lint-setup`.

- `CODE_OF_CONDUCT.md` is the
  [Contributor Covenant](https://www.contributor-covenant.org/) 3.0, with the
  reporting contact filled in and its recommended enforcement ladder adopted
  unchanged.

- `SECURITY.md` asks for vulnerabilities to be reported privately, through
  GitHub's private vulnerability reporting.

- Turn that reporting on in every public repository, as
  [`repo github-settings apply`](#apply-the-shared-github-settings-with-iglootools)
  does. It is off by default, and without it the Security tab offers reporters
  nothing to click while the policy tells them to use it. A private repository
  cannot have it, and falls back to the email address in `SECURITY.md`.

- Check that a repository picks up the organization's files: this should name
  `iglootools/.github`:

  ```bash
  gh api repos/<owner>/<repo>/community/profile -q .files.code_of_conduct_file.html_url
  ```
