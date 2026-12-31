"""
Split one large module, as SPLITS says, and tidy the imports that leaves.

    uv run --no-sync python tmp-refactoring/split.py NAME

Each split renames the private names its new modules share, moves the module where it
becomes a package, extracts each new module, and says what each one is.
"""

import ast
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from restructure import extract, module_path, move_modules


@dataclass(frozen=True)
class Part:
    """A module to extract: its dotted name, its docstring, and the names it takes."""

    module: str
    doc: str
    names: str


@dataclass(frozen=True)
class Split:
    """How one module is split; *doc* is the docstring of what is left of it."""

    source: str
    doc: str
    parts: tuple[Part, ...]
    moved_to: str = ""
    package_doc: str = ""
    renames: dict[str, str] = field(default_factory=dict[str, str])
    documented: dict[str, str] = field(default_factory=dict[str, str])
    """The docstrings of the functions *renames* makes public, by their new name."""
    commands: str = ""
    """The command modules of a CLI package, in the order `--help` lists them."""
    replaced: tuple[tuple[str, str, str], ...] = ()
    """What the rewriting leaves badly said: a file, its text, and the text instead."""


APP = "The `iglootools {}` command group, which every command registers on."
BOARD = "src/iglootools/workspace/cli/adoptboard.py"

SPLITS = {
    "pullrequests": Split(
        "iglootools.pullrequests.merge",
        """
Merge a pull request once every check has passed, then delete its branch.

`iglootools.pullrequests.watch` waits for the verdict; this acts on it.

- The merge names the head commit it assessed, so a push that lands in between is
  refused by GitHub rather than merged unchecked.
- The branch is deleted only after GitHub reports the pull request merged, and only when
  it belongs to the same repository. Deleting it earlier closes the pull request.
""",
        (
            Part(
                "iglootools.pullrequests.pulls",
                "",
                "PullRequest _full_name parse_pull fetch_pull",
            ),
            Part(
                "iglootools.pullrequests.checks",
                """
The checks on a pull request's head commit, and those its base branch requires.

- Every check run on the head commit counts, not only the latest per name. Reopening a
  pull request starts a second run of the same workflow, and the ruleset waits for it.
- A workflow run that was cancelled for a newer one does not count. GitHub sometimes
  starts two runs for one push, and the workflow's concurrency group cancels the first.
  Its jobs then read as cancelled, and a job that sums them up as failed, whatever the
  second run finds. A cancelled run that nothing replaced still counts as failed.
""",
                "FAILED_CONCLUSIONS FAILED_STATES Check WorkflowRun parse_workflow_runs"
                " parse_checks _parse_check_run _job_of _suite_of parse_required"
                " fetch_checks fetch_required",
            ),
            Part(
                "iglootools.pullrequests.verdict",
                """
Decide what a pull request waits for, from what GitHub reports.

`assess` decides whether it may merge, and `assess_checks` reads the checks alone. Both
are pure; `iglootools.pullrequests.watch` fetches and sleeps. Each guard was earned:

- "No checks reported" means "not yet", never "nothing failed". GitHub registers check
  runs a few seconds after a push, so a loop that trusts an empty list merges too early.
  The checks a ruleset requires are waited for by name; in a repository that requires
  none, the first check is waited for during a settling period.
- "Blocked" with every check green is waited on for a grace period before it counts.
  GitHub recomputes the merge state a few seconds after the last required check passes,
  so a poll in between still reads the block the missing check caused. Only a block that
  outlasts the grace, such as a required review, is refused. The grace starts once every
  check is green, so a long run of checks does not use it up.
- The head commit the caller pushed is waited for during the settling period. GitHub
  reports a force-pushed pull request with its previous head for a few seconds, and that
  commit's failed checks would otherwise refuse the new one before its checks start.
  Once settled, GitHub's head stands: the caller's may be stale, not GitHub's.
- A conflict is refused once settled when a check has not started. GitHub runs no
  `pull_request` workflow while the branch conflicts with its base, so that check would
  be waited for until the timeout. The settling period leaves GitHub the time to
  recompute the merge state after a push that resolved the conflict.
""",
                "MERGEABLE_STATES Action VerdictKind Verdict assess assess_checks",
            ),
            Part(
                "iglootools.pullrequests.watch",
                "Look at a pull request until its checks leave nothing to wait for.",
                "Waiting Report Look look_at_checks wait_for_verdict",
            ),
        ),
    ),
    "github-settings": Split(
        "iglootools.github.settings",
        "Compare every shared setting of a repository, or say why it cannot be read.",
        (
            Part(
                "iglootools.github.settings.organization",
                "Check the organization's apps, which the shared workflows rely on.",
                "RENOVATE_APP LOCK_APP OrganizationCheckKind OrganizationCheck"
                " check_organization _installed",
            ),
            Part(
                "iglootools.github.settings.model",
                "A repository's shared settings, and how each one compares.",
                "SettingKind SettingState Request SettingCheck RepositoryFacts",
            ),
            Part(
                "iglootools.github.settings.facts",
                "Read what decides a repository's shared settings, from GitHub.",
                "PREFLIGHT_WORKFLOW LOCK_WORKFLOW PYPROJECT REQUIRED_JOBS read_facts"
                " parse_job_names",
            ),
            Part(
                "iglootools.github.settings.rulesets",
                "Build the rulesets every repository shares, and compare them.",
                "ACTIONS_INTEGRATION_ID build_main_ruleset build_release_tag_ruleset"
                " compare_ruleset dropped_refs _included_refs _normalized"
                " fetch_rulesets check_ruleset",
            ),
            Part(
                "iglootools.github.settings.features",
                "Compare the settings of a repository that are not rulesets.",
                "LOCK_SECRETS SECRET_SCANNING WORKFLOW_TOKEN check_vulnerability_alerts"
                " _enabled_check check_security_updates"
                " check_private_vulnerability_reporting check_secret_scanning"
                " check_workflow_token check_lock_secrets",
            ),
            Part(
                "iglootools.github.settings.applying",
                "Send the requests that bring settings in line, or word them for `gh`.",
                "apply_fixes gh_command",
            ),
        ),
        moved_to="iglootools.github.settings.review",
        package_doc="""
The GitHub settings every iglootools repository shares: read, compared and applied.

These settings live outside the repository's files, so nothing reviews them, and a
repository recreated from its contents comes back without them. This package is their
one definition: guidelines/project-setup/repository.md and dependency-automation.md say
what each is for, and `iglootools repo github-settings` and `workspace github-settings`
apply them. What differs between repositories is read from the repository itself rather
than configured: whether it is private, the jobs its preflight workflow has, whether it
regenerates mise.lock, and the release tag prefixes its pyproject.toml declares.

Reading decides, for each setting, the requests that would bring it in line; applying
sends them. A setting GitHub cannot have here, such as a ruleset on a private repository
on the free plan, is unavailable rather than wrong. Settings that hold a secret, and the
organization's apps, are only checked: they are set up by hand, once.
""",
        renames={
            "_rulesets": "fetch_rulesets",
            "_ruleset_check": "check_ruleset",
            "_vulnerability_alerts": "check_vulnerability_alerts",
            "_security_updates": "check_security_updates",
            "_private_vulnerability_reporting": "check_private_vulnerability_reporting",
            "_workflow_token": "check_workflow_token",
            "_lock_secrets": "check_lock_secrets",
        },
        documented={
            "fetch_rulesets": "Return the repository's own rulesets, in full.",
            "check_ruleset": "Compare the live ruleset with *wanted*.",
            "check_vulnerability_alerts": "Check Dependabot's alerts are on.",
            "check_security_updates": "Check Dependabot's security updates are on.",
            "check_private_vulnerability_reporting": "Check it is on.",
            "check_workflow_token": "Compare the token with WORKFLOW_TOKEN.",
            "check_lock_secrets": "Check that LOCK_SECRETS reach the repository.",
        },
        replaced=(
            (
                "src/iglootools/github/cliwiring/settings.py",
                'RENOVATE_LOCK_APP: f"{settings_organization.LOCK_APP} app",',
                (
                    "RENOVATE_LOCK_APP: (\n"
                    '        f"{settings_organization.LOCK_APP} app"\n    ),'
                ),
            ),
        ),
    ),
    "project": Split(
        "iglootools.project",
        "The project a command works on: what its pyproject.toml says it is.",
        (
            Part(
                "iglootools.project.errors",
                "Why the tools cannot work from a pyproject.toml.",
                "ProjectErrorKind ProjectError",
            ),
            Part(
                "iglootools.project.reading",
                "Read values of `[tool.iglootools]`, refusing one of the wrong shape.",
                "read_iglootools_table _error_kind read_string read_boolean read_count"
                " _is_strings read_globs read_strings",
            ),
            Part(
                "iglootools.project.settings",
                "What the checks run, read from `[tool.iglootools]`.",
                "DEFAULT_DEMO_SCRIPT Suite Runtime Runtimes OwnCommand RetryWhen"
                " DEFAULT_RETRY_DAYS MOST_RETRIES MOST_RETRY_DAYS RetryPolicy Settings"
                " load_settings _SLUG _runtimes _runtime _own_command _argv _retry"
                " _suite",
            ),
        ),
        moved_to="iglootools.project.metadata",
        package_doc="""
The project a command works on, and what the checks run, read from its pyproject.toml.

Every `[tool.iglootools]` key is listed in iglootools.project.declared, which the
settings table in guidelines/project-setup/iglootools-cli.md is generated from; a key it
does not list is refused. Every default fits nbkp and photree, so a project writes only
the keys it needs to change. metadata.load_project reads what needs a [project] table,
and settings.load_settings what the checks run, which a project that builds no package
has too.
""",
        renames={
            "_iglootools_table": "read_iglootools_table",
            "_string": "read_string",
            "_boolean": "read_boolean",
            "_count": "read_count",
            "_globs": "read_globs",
            "_strings": "read_strings",
        },
        documented={
            "read_string": "Return the string at *key*, or *default*.",
            "read_boolean": "Return the boolean at *key*, False without one.",
            "read_strings": "Return the strings at *key*, none without one.",
        },
    ),
    "declared-settings": Split(
        "iglootools.projectsettings",
        """
Every key a project may write under `[tool.iglootools]` in its pyproject.toml.

SETTINGS is the one list of them: iglootools.project.keyproblems refuses a key it does
not hold, and the settings table in guidelines/project-setup/iglootools-cli.md is
generated from it (`iglootools common settings-table`), so the table names every key the
commands read. Why each default fits most projects, and when to write one, is in that
guideline.
""",
        (
            Part(
                "iglootools.project.keyproblems",
                "Find the keys of `[tool.iglootools]` that no declared setting has.",
                "KeyProblemKind KeyProblem _SETTING_PATHS find_key_problems _problems"
                " _problems_at _matches _fits _is_setting _starts_a_setting",
            ),
        ),
        moved_to="iglootools.project.declared",
    ),
    "claude-plugins": Split(
        "iglootools.claude.plugins",
        "Sync the plugins: read, decide, then carry it out unless it is a dry run.",
        (
            Part(
                "iglootools.claude.listing",
                "What `claude plugin` lists: marketplaces, and plugins installed.",
                "Installs known_marketplaces installed project_installs user_scoped"
                " active_in list_plugins _run_json command_output",
            ),
            Part(
                "iglootools.claude.pluginsync.model",
                "What syncing the plugins reads, decides and reports.",
                "PluginAction PluginStepProblemKind PluginStepProblem PluginStep"
                " PluginSyncProblemKind PluginSyncProblem PluginSync PluginFacts"
                " PluginPlan",
            ),
            Part(
                "iglootools.claude.pluginsync.facts",
                "Read which plugins the projects enable, and what the machine has.",
                "read_plugin_facts _declared _declared_or_none _read_enabled"
                " _enabled_or_problem",
            ),
            Part(
                "iglootools.claude.pluginsync.plan",
                "Decide which marketplaces and plugins to add, install or update.",
                "plan_plugins",
            ),
            Part(
                "iglootools.claude.pluginsync.carryout",
                "Carry out a plugin plan, and read back what each plugin ended on.",
                "carry_out _confirm _active_or_problem _confirmed _marketplace_command"
                " _carry_out_step",
            ),
        ),
        moved_to="iglootools.claude.pluginsync.syncing",
        package_doc="""
Bring the Claude Code plugins each project enables up to date, at project scope.

A project commits which plugins it enables, in `.claude/settings.json`, but whether
one is installed, and which version, is recorded only on the machine. Each marketplace
the plugins come from is added where the machine lacks it, from where a project declares
it under `extraKnownMarketplaces`, and refreshed otherwise; then each enabled plugin is
updated where it is installed for the project and installed where it is not. A session
in any project then loads what the project asks for, at the newest version its
marketplace serves, once Claude Code is restarted or its plugins reloaded there.
""",
        renames={
            "_project_installs": "project_installs",
            "_list": "list_plugins",
            "_output": "command_output",
        },
        documented={
            "project_installs": "Return the project-scope installs of *listing*.",
            "command_output": "Return what a failed command said.",
        },
        replaced=(
            (
                "src/iglootools/claude/plugin.py",
                (
                    "each machine; iglootools.claude.pluginsync.syncing installs and"
                    " updates\nthem. After an adopt,"
                ),
                (
                    "each machine; iglootools.claude.pluginsync installs and"
                    " updates\nthem."
                    " After an adopt,"
                ),
            ),
        ),
    ),
    "adopt": Split(
        "iglootools.adoption.adopt",
        "Move a project to a release of iglootools/common, through a pull request.",
        (
            Part(
                "iglootools.adoption.change",
                "Make and push the change that moves a project to a release.",
                "commit_message TAIL_LINES Change PushedChange push_change_keeping"
                " _push_change _write_anew _trusting _move_pins _regenerate",
            ),
        ),
        renames={
            "_Change": "Change",
            "_PushedChange": "PushedChange",
            "_push_change_keeping": "push_change_keeping",
        },
    ),
    "release": Split(
        "iglootools.common.release",
        "Run a release: the bump merged once green, then the tags.",
        (
            Part(
                "iglootools.common.release.events",
                "What a release reports as it happens.",
                "Tagged ReleaseEvent Report",
            ),
            Part(
                "iglootools.common.release.plan",
                "Decide which stages of a release are left, from what GitHub has.",
                "PLUGIN_JSON Stage PlanKind REFUSALS Plan FULL plan continue_bump"
                " bump_branch tag_exists remote_version plan_from_github",
            ),
            Part(
                "iglootools.common.release.tagging",
                "Tag a release both ways, and check that both tags name one commit.",
                "TagMismatchError tag_release plugin_tag plain_tag",
            ),
            Part(
                "iglootools.common.release.bumping",
                "Bump the version in plugin.json, on a branch of its own.",
                "_VERSION_FIELD VersionFieldError bump push_bump",
            ),
        ),
        moved_to="iglootools.common.release.releasing",
        package_doc="""
Cut a release of iglootools/common, as docs/releasing-and-publishing.md describes.

The version bump goes through a pull request merged once green, like any change. Only
then are the two tags made, on the merge commit: `iglootools--v<version>`, which `claude
plugin tag` creates and the plugin installs by, and the plain `v<version>`, which
projects pin the workflows, presets and command by. Both must name the same commit, and
the release checks that they do.

Both the bump and the tags are made in temporary worktrees started from origin's
default branch, so the checkout the release runs from is never switched: it works while
another worktree holds the default branch, or someone works in the checkout.
""",
    ),
    "toolchain": Split(
        "iglootools.workspace.toolchain",
        """
What the workspace inherits from common's newest release: its version and its tools.

The workspace's `mise.toml` is not a template: it holds the entries of common's own
`mise.toml` at the release that INHERITED names, with their values, so a guideline
change reaches the workspace through common's file, which follows the guidelines. mise
applies the workspace's `mise.toml` in every project below it too, so INHERITED names
only what each project sets the same way: the tools, the uv variables, sourcing the uv
environment and installing it, both of which mise does for the nearest uv project.
""",
        (
            Part(
                "iglootools.workspace.setup",
                """
The workspace's own setup: the iglootools command at common's newest release.

The workspace is set up as a project without Python of its own is
(guidelines/project-setup/iglootools-cli.md): a `pyproject.toml` declaring the command
as a dev dependency pinned to the release, locked in `uv.lock` and installed in `.venv`,
and a `mise.toml` that makes `iglootools` work there bare, as in every project.
Workspace sync writes both files for each new release, which is what keeps them on it.
It also writes the workspace's `.claude/settings.json`, which enables the iglootools
plugin and the language server every project with Python enables, so a Claude Code
session opened in the workspace gets the guidelines.
""",
                "CLAUDE_SETTINGS INSTALLED_FROM SetupStepKind SetupStep SetupFailure"
                " SetupProblem SetupResult SetupState read_setup_state plan_set_up"
                " set_up _carry_out _install _read",
            ),
            Part(
                "iglootools.workspace.setupfiles",
                "Render the files that set the workspace up as a project.",
                "HEADER _BARE_KEY UnrenderableValueError render_mise_config _key _value"
                " render_pyproject render_claude_settings",
            ),
        ),
    ),
    "generate": Split(
        "iglootools.githubworkflows.generate",
        """
Generate the workflows that call common's, from its templates, rather than write them.

The callers of the shared workflows are the same in every project but for a few values,
so each is a template beside this module (templates/), rendered with what differs:

- where it calls the shared workflow: common at the release uv.lock resolved the
  iglootools command to, or, in common itself, its own copy by local path;
- the mise version, kept from the file as it stands, since Renovate moves it there,
  else taken from another of the project's workflows;
- the demo's system packages, from `[tool.iglootools.demo] apt-packages`;
- the files the link checker checks, from `[tool.iglootools.links] paths`.

The shared retry workflow reads its settings itself, so its caller holds none of them.
""",
        (
            Part(
                "iglootools.githubworkflows.callers",
                """
Which generated workflows a project gets.

That follows from its files (shared-workflows.md › Generate the shared workflows'
callers), less those it writes by hand, listed in
`[tool.iglootools.workflows] hand-written`.
""",
                "Facts Template TEMPLATES TEMPLATE_NAMES wanted",
            ),
            Part(
                "iglootools.githubworkflows.misepin",
                "The mise version a workflow pins.",
                "MISE_VERSION_MARKER _MISE_VERSION mise_version mise_version_key",
            ),
            Part(
                "iglootools.githubworkflows.rendering",
                "Render a generated workflow from its template.",
                "WORKFLOWS_DIR HEADER COMMON_WORKFLOWS _USES MISE_SLOT APT_SLOT"
                " _LINK_PATHS_SLOT Pin uses GenerateErrorKind GenerateError render"
                " _joined _without_unset _comments_above",
            ),
        ),
        renames={"_MISE_SLOT": "MISE_SLOT", "_APT_SLOT": "APT_SLOT"},
    ),
    "setup-model": Split(
        "iglootools.projectsetup.model",
        "What the setup rules read of a project: its files, parsed and as lines.",
        (
            Part(
                "iglootools.projectsetup.findings",
                "The setup rules by name, and what one finds.",
                "SetupRule SetupFinding",
            ),
            Part(
                "iglootools.projectsetup.lookup",
                "Find a task or a key of a project's files, and the line it is on.",
                "task_line _run_entries task_commands pyproject_line table_line",
            ),
            Part(
                "iglootools.projectsetup.reading",
                "Read a project's files into what the setup rules judge.",
                "_RUNS_GIT ProjectSource read_project is_dockerfile _toml _jsonc _lines"
                " _text _json",
            ),
        ),
    ),
    "editor-rules": Split(
        "iglootools.projectsetup.rules.editor",
        """
The editor rules of ide.md: what VSCode installs, here and in the dev container.

`.vscode/settings.json` names extensions, as formatters; `.vscode/extensions.json`
recommends the ones to install; a dev container installs its own list, since it does
not offer the recommendations. A setting whose extension is missing does nothing,
silently, so each of those three must agree with the others.
""",
        (
            Part(
                "iglootools.projectsetup.extensionedit",
                "Edit a dev container's list of extensions, its comments kept.",
                "_VSCODE_BLOCK _EXTENSIONS_KEY _ITEM_LINE _OPEN_AND_CLOSE _STRING"
                " _TOKEN _SILENCED recommendations with_extensions _Entry"
                " _extensions_span _blanked _entries _inline _indent_inside",
            ),
        ),
    ),
    "environment-rules": Split(
        "iglootools.projectsetup.rules.environment",
        """
The rules about how a project runs its tools, and what it keeps out or pins.

The formatters it installs (formatting.md), the git variables a test suite clears, the
files it keeps out of its repository (repository.md, cli-demo.md) and the pin on the
iglootools command (iglootools-cli.md). check_environment also runs uv's rules, the
Python package's and Dependabot's.
""",
        (
            Part(
                "iglootools.projectsetup.rules.uvsetup",
                "The rules on how uv finds the interpreter and mise installs with it.",
                "UV_ENVIRONMENT POSTINSTALL mise_line check_uv check_uv_interpreter"
                " _env_value check_deps_uv _runs check_install_tasks",
            ),
            Part(
                "iglootools.projectsetup.rules.pythonpackage",
                "The rules on a Python package: its tests, version and contents.",
                "DYNAMIC_VERSIONING check_python_package dev_dependencies"
                " check_pytest_xdist _runs_pytest_serially check_versioning"
                " check_packaging",
            ),
            Part(
                "iglootools.projectsetup.rules.dependabot",
                "The rule that leaves version updates to Renovate, not Dependabot.",
                "_ECOSYSTEM _NO_VERSION_UPDATES dependabot_entries check_dependabot",
            ),
        ),
        renames={"_dev_dependencies": "dev_dependencies"},
        documented={
            "dev_dependencies": "Return the dev group's requirements, as written.",
        },
    ),
    "docs-cli": Split(
        "iglootools.docs.cli",
        "The `iglootools docs lint` command.",
        (
            Part("iglootools.docs.cli.app", APP.format("docs"), "app"),
            Part(
                "iglootools.docs.output",
                "Word what the docs lint finds.",
                "_DOC_MESSAGES format_doc_finding",
            ),
            Part(
                "iglootools.docs.cli.toc_cmd",
                "The `iglootools docs toc` command.",
                "AddWithCheckError _describe_toc_error toc",
            ),
            Part(
                "iglootools.docs.cli.depgraph_cmd",
                "The `iglootools docs depgraph` command.",
                "GraphFormat _describe_depgraph_error depgraph _module_graph",
            ),
            Part(
                "iglootools.docs.cli.cli_reference_cmd",
                "The `iglootools docs cli` command.",
                "cli_reference",
            ),
            Part(
                "iglootools.docs.cli.tasks_cmd",
                "The `iglootools docs tasks` command.",
                "task_reference",
            ),
        ),
        moved_to="iglootools.docs.cli.lint_cmd",
        package_doc="The `iglootools docs` commands: references, TOCs, the docs lint.",
        commands="toc_cmd depgraph_cmd cli_reference_cmd tasks_cmd lint_cmd",
    ),
    "common-cli": Split(
        "iglootools.common.cli",
        "The `iglootools common rule-tables` command.",
        (
            Part("iglootools.common.cli.app", APP.format("common"), "app"),
            Part(
                "iglootools.common.cli.sections",
                "Regenerate a generated section of a document in common.",
                "Section regenerate_section",
            ),
            Part(
                "iglootools.common.cli.release_cmd",
                "The `iglootools common release` command.",
                "VERSION_ARGUMENT release _release_plan_or_exit",
            ),
            Part(
                "iglootools.common.cli.check_indexes_cmd",
                "The `iglootools common check-indexes` command.",
                "check_indexes",
            ),
            Part(
                "iglootools.common.cli.checked_by_cmd",
                "The `iglootools common checked-by` command.",
                "checked_by_cmd",
            ),
            Part(
                "iglootools.common.cli.project_hooks_cmd",
                "The `iglootools common project-hooks` command.",
                "project_hooks_cmd _describe_hooks_error",
            ),
            Part(
                "iglootools.common.cli.project_skills_cmd",
                "The `iglootools common project-skills` command.",
                "project_skills_cmd _describe_skills_error",
            ),
            Part(
                "iglootools.common.cli.usage_table_cmd",
                "The `iglootools common usage-table` command.",
                "usage_table_cmd command_rows",
            ),
            Part(
                "iglootools.common.cli.settings_table_cmd",
                "The `iglootools common settings-table` command.",
                "settings_table_cmd",
            ),
        ),
        moved_to="iglootools.common.cli.rule_tables_cmd",
        package_doc="The `iglootools common` commands: maintain iglootools/common.",
        renames={"_Section": "Section", "_regenerate_section": "regenerate_section"},
        commands="release_cmd check_indexes_cmd checked_by_cmd project_hooks_cmd"
        " project_skills_cmd usage_table_cmd settings_table_cmd rule_tables_cmd",
    ),
    "workflows-cli": Split(
        "iglootools.githubworkflows.cli",
        "The `iglootools github-workflows lint` command.",
        (
            Part(
                "iglootools.githubworkflows.cli.app",
                APP.format("github-workflows"),
                "app",
            ),
            Part(
                "iglootools.githubworkflows.cli.annotations",
                "Print a message as GitHub Actions shows it on the run.",
                "annotate",
            ),
            Part(
                "iglootools.githubworkflows.cli.checkout_release_cmd",
                "The `iglootools github-workflows checkout-release` command.",
                "GITHUB_OUTPUT_OPTION _outputs checkout_release_cmd _checkout_release",
            ),
            Part(
                "iglootools.githubworkflows.cli.link_report_cmd",
                "The `iglootools github-workflows link-report` command.",
                "_RUN_VARIABLES _run_url _read_report link_report_cmd _act_on_report",
            ),
            Part(
                "iglootools.githubworkflows.cli.retry_scheduled_cmd",
                "The `iglootools github-workflows retry-scheduled` command.",
                "retry_scheduled_cmd format_retry",
            ),
            Part(
                "iglootools.githubworkflows.cli.generate_cmd",
                "The `iglootools github-workflows generate` command.",
                "generate_cmd",
            ),
        ),
        moved_to="iglootools.githubworkflows.cli.lint_cmd",
        package_doc="""
The `iglootools github-workflows` commands: what GitHub Actions workflows are and run.

`lint` checks the project's workflow files, and `generate` writes those generated from
common's templates; `checkout-release` and `link-report` are steps the workflows run, in
a release's jobs and in the shared link checker, and `retry-scheduled` the one the
shared retry workflow runs.
""",
        renames={"_annotate": "annotate"},
        documented={"annotate": "Print *message* as an annotation of the run."},
        commands="checkout_release_cmd link_report_cmd retry_scheduled_cmd generate_cmd"
        " lint_cmd",
    ),
    "checks-cli": Split(
        "iglootools.checks.cli",
        "The commands that run a family of checks, and preflight, which runs several.",
        (
            Part(
                "iglootools.checks.cli.running",
                "Run checks for a command: choose them, check their needs, report.",
                "context available ensure_runtime_used invoke _format_command _execute"
                " _ready run_checks run_family",
            ),
            Part(
                "iglootools.checks.cli.mise_tasks_cmd",
                "The `iglootools repo mise-tasks` command.",
                "mise_tasks",
            ),
            Part(
                "iglootools.checks.cli.checks_cmd",
                "The `iglootools repo checks` command.",
                "checks_cmd",
            ),
        ),
        moved_to="iglootools.checks.cli.family_cmds",
        package_doc="""
The `iglootools repo` commands that run the checks.

lint, fmt, gen, lock, test and preflight, plus `mise-tasks`, which generates their
mise aliases, and `checks`, which lists them all with the files each reads. They have no
Typer app of their own: `iglootools.repo.cli.composed` registers them.
""",
        renames={
            "_context": "context",
            "_available": "available",
            "_ensure_runtime_used": "ensure_runtime_used",
            "_family": "run_family",
        },
        documented={
            "context": "Return what decides the project's checks.",
            "available": "Return the project's checks, or exit on a bad one.",
            "run_family": "Run or list *family*'s checks, or those of *names*.",
        },
    ),
    "adopt-board": Split(
        "iglootools.workspace.cli.adopt_common_cmd",
        "",
        (
            Part(
                "iglootools.workspace.cli.adoptboard",
                "The live table of an adoption: one row per project, as it moves.",
                "_Row Board _event_pull _board_project adopt_mark",
            ),
        ),
        renames={"_Board": "Board", "_adopt_mark": "adopt_mark"},
        replaced=(
            (
                BOARD,
                "live: bool) -> None:\n",
                (
                    "live: bool) -> None:\n"
                    '        """Start each row; without *live*, print the events."""\n'
                ),
            ),
            (
                BOARD,
                "event: adoption_events.AdoptEvent) -> None:\n",
                (
                    "event: adoption_events.AdoptEvent) -> None:\n"
                    '        """Show *event* as what the project *name* is doing."""\n'
                ),
            ),
            (
                BOARD,
                "outcome: adoption_outcome.Outcome) -> None:\n",
                (
                    "outcome: adoption_outcome.Outcome) -> None:\n"
                    '        """Show how the project *name* ended."""\n'
                ),
            ),
            (
                BOARD,
                "def table(self) -> Table:\n",
                (
                    "def table(self) -> Table:\n"
                    '        """Return the board as it stands, to draw."""\n'
                ),
            ),
        ),
    ),
}


def main(name: str) -> None:
    """Make the split *name*."""
    split = SPLITS[name]
    path = module_path(split.source)
    text = path.read_text(encoding="utf-8")
    for old, new in split.renames.items():
        text = re.sub(rf"(?<![\w.]){old}(?!\w)", new, text)
    for function, doc in split.documented.items():
        text = _with_docstring(text, function, doc)
    path.write_text(text, encoding="utf-8")
    left = split.moved_to or split.source
    if split.moved_to:
        # Through another name: a package cannot take a module's name while it is there.
        held = f"{split.source}_held"
        move_modules({split.source: held})
        move_modules({held: split.moved_to})
    for part in split.parts:
        extract(left, part.module, part.doc, _set(part.names))
    if split.doc:
        _document(module_path(left), split.doc)
    if split.package_doc:
        _document(module_path(left).parent / "__init__.py", split.package_doc)
    if split.commands:
        _register(module_path(left).parent, split.commands.split())
    for file, old, new in split.replaced:
        found = Path(file).read_text(encoding="utf-8")
        if old not in found:
            said = f"{old!r} is not in {file}"
            raise SystemExit(said)
        Path(file).write_text(found.replace(old, new), encoding="utf-8")
    fix = ["ruff", "check", "--quiet", "--fix", "--select", "F401,I001,COM812"]
    form = ["ruff", "format", "--quiet"]
    # Twice: formatting wraps lines, which then lack their trailing comma.
    for command in (fix, form, fix, form):
        subprocess.run([*command, "src", "tests"], check=True)


def _set(names: str) -> frozenset[str]:
    return frozenset(names.split())


COMMANDS = """
# isort: skip_file
# Imported for their side effect: each module registers its commands on `app`, and
# `--help` lists them in the order they register, so this order is the one users see.
# The redundant `x as x` alias tells ruff and ty the import is intentional.
from {package} import (
{modules}
)
from {package}.app import app

__all__ = ["app"]
"""


def _register(directory: Path, commands: list[str]) -> None:
    """Have the CLI package at *directory* register *commands*, and expose its app."""
    init = directory / "__init__.py"
    package = ".".join(directory.relative_to("src").parts)
    modules = "\n".join(f"    {command} as {command}," for command in commands)
    text = init.read_text(encoding="utf-8").rstrip("\n")
    init.write_text(
        f"{text}\n{COMMANDS.format(package=package, modules=modules)}",
        encoding="utf-8",
    )
    # They read the package's app, whichever module it is in.
    root = "src/iglootools/cli.py"
    subprocess.run(["git", "checkout", "--quiet", "HEAD", "--", root], check=True)


def _with_docstring(text: str, function: str, doc: str) -> str:
    """Return the module *text* with *doc* as the docstring of *function*."""
    node = next(
        node
        for node in ast.parse(text).body
        if isinstance(node, ast.FunctionDef) and node.name == function
    )
    lines = text.splitlines(keepends=True)
    first = min(node.body[0].lineno - 1, _signature_end(lines, node.lineno - 1))
    return "".join([*lines[:first], f'    """{doc}"""\n', *lines[first:]])


def _signature_end(lines: list[str], start: int) -> int:
    """Return the index of the line after the signature that starts at *start*."""
    return next(i for i in range(start, len(lines)) if lines[i].endswith(":\n")) + 1


def _document(path: Path, doc: str) -> None:
    """Replace the docstring the module at *path* starts with."""
    text = path.read_text(encoding="utf-8")
    _, _, rest = text.removeprefix('"""').partition('"""')
    path.write_text(f'"""{doc}"""{rest}', encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
