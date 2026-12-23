"""
The `iglootools repo` commands: work on the repository checked out at --root.

Each is the one-repository form of a workspace command, on the same core and options:
`repo adopt-common` of `workspace adopt-common`, `repo sync` of `workspace sync`, and
likewise status, renovate, run, prune-branches and github-settings. The workspace
commands run them on every repository of the organization at once. `merge-when-green`
has no workspace form: it merges one pull request, then tidies this checkout; nor has
`lint-commits`, which checks the branch checked out.
"""

import dataclasses
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Annotated

import typer

from iglootools import pins
from iglootools.adoption import (
    adopt as adoption,
    cli as adoption_cli,
    output as adoption_output,
)
from iglootools.build import cli as build_cli, locks
from iglootools.checks import cli as checks_cli
from iglootools.claude import plugin, plugins
from iglootools.cliwiring import (
    FILE_OPTION,
    OUTPUT_OPTION,
    REPO_OPTION,
    Mark,
    OutputFormat,
    emit,
    ensure,
    github_session,
    invocation,
    marked,
    say,
    spinning,
    tool_settings,
    warn,
)
from iglootools.dependencies import cli as dependencies_cli
from iglootools.git import commitlint, local, worktree
from iglootools.git.local import GitStepError
from iglootools.github import (
    cli as github_cli,
    merge,
    output as github_output,
    settings,
)
from iglootools.github.client import GitHub, GitHubError, Repository, origin_repository
from iglootools.github.repositories import OrganizationRepository, get_repository
from iglootools.preflight import requirements
from iglootools.process import capture
from iglootools.projectsetup import cli as setup_cli
from iglootools.workspace import (
    clone,
    run as workspace_run,
    status,
    sync,
    toolchain,
)
from iglootools.workspace.cli import (
    options as workspace_options,
    prune_branches_cmd as workspace_prune,
    status_cmd as workspace_status,
    sync_cmd as workspace_sync,
)

app = typer.Typer(
    help="Work on the repository at --root, as workspace does on every one.",
    no_args_is_help=True,
)
app.command("run", context_settings=build_cli.EXTRA_ARGS)(build_cli.build)


app.command("preflight")(checks_cli.preflight)
app.command("lint")(checks_cli.lint)
app.command("fmt")(checks_cli.fmt)
app.command("gen")(checks_cli.gen)
app.command("lock")(checks_cli.lock)
app.command("test")(checks_cli.run_tests)
app.command("mise-tasks")(checks_cli.mise_tasks)
app.command("checks")(checks_cli.checks_cmd)


@app.command("preflight-quick")
def preflight_quick_cmd(
    ctx: typer.Context,
    *,
    fix: Annotated[bool, build_cli.FIX_OPTION] = False,
    dry_run: Annotated[bool, checks_cli.DRY_RUN_OPTION] = False,
) -> None:
    """Run every lint and the quick tests, each check once: `preflight --quick`."""
    checks_cli.preflight(ctx, quick=True, fix=fix, dry_run=dry_run)


@app.command("adopt-common")
def adopt_common_cmd(
    ctx: typer.Context,
    version: Annotated[str | None, adoption_cli.ADOPTED_VERSION_ARGUMENT] = None,
    repo: Annotated[str | None, REPO_OPTION] = None,
    *,
    no_merge: Annotated[
        bool,
        typer.Option("--no-merge", help="Open the pull request, do not merge it."),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Show the pins that would move."),
    ] = False,
    skip_plugin: Annotated[bool, adoption_cli.SKIP_PLUGIN_OPTION] = False,
    latest: Annotated[bool, adoption_cli.LATEST_OPTION] = False,
    keep_worktree: Annotated[bool, adoption_cli.KEEP_WORKTREE_OPTION] = False,
    skip_fast_forward: Annotated[bool, adoption_cli.SKIP_FAST_FORWARD_OPTION] = False,
) -> None:
    """
    Move every pin on iglootools/common to a release, through a pull request.

    Moves the reusable workflows (to the release's commit), the iglootools command and
    the Renovate presets, adds the dependency graph submission's caller to a project
    with a uv.lock that lacks one, listed in its CI document, and regenerates uv.lock,
    in a temporary worktree started from
    GitHub's default branch: the checkout is left as it is, whatever branch it is on
    and whatever changes it has. Then opens a pull request and merges it once every
    check has passed, as merge-when-green does, and fast-forwards the checkout's default
    branch where that is safe. Once the project is on the release, updates the Claude
    Code plugin installed for it, when its .claude/settings.json enables the plugin.
    Safe to run again: it picks up from the pull request or branch an earlier run left,
    and does nothing once the release is in place. To finish the branch by hand, pass
    --no-merge and check the branch out in any worktree.
    """
    ensure(ctx, requirements.COMMON)
    workplace = adoption.Workplace(
        keep_worktree=keep_worktree,
        skip_fast_forward=skip_fast_forward,
    )
    root = invocation(ctx).root
    repository, github = github_session(ctx, repo)
    version = adoption_cli.adopted_version_or_exit(github, version, latest=latest)
    try:
        sha = pins.tag_commit(github, version)
        if dry_run:
            found = adoption.plan(root, version, sha)
            for line in adoption_output.format_adopt_preview(
                adoption.preview(
                    root,
                    github,
                    repository,
                    found,
                    merge_it=not no_merge,
                    update_plugin=not skip_plugin and plugin.is_enabled(root),
                    workplace=workplace,
                ),
            ):
                say(f"[dry-run] {line}")
            return
        outcome = adoption.adopt(
            root,
            github,
            repository,
            version,
            sha,
            merge_it=not no_merge,
            report=lambda event: say(adoption_output.format_adopt_event(event)),
            sleep=time.sleep,
            now=time.monotonic,
            workplace=workplace,
        )
    except (
        GitHubError,
        GitStepError,
        plugin.PluginError,
        adoption.KeptWorktreeError,
    ) as error:
        detail = adoption_output.format_adopt_failure(error)
        warn(marked(Mark.FAILED, f"{repository.slug}: {detail}"))
        raise typer.Exit(1) from None
    where = f"#{outcome.pull_number}" if outcome.pull_number is not None else ""
    if not outcome.succeeded:
        warn(
            marked(
                Mark.FAILED,
                f"{repository.slug}{where}: not merged, "
                f"{adoption_output.format_adopt_outcome(outcome)}.",
            ),
        )
        raise typer.Exit(1)
    said = adoption_output.format_adopt_outcome(outcome)
    say(marked(Mark.OK, f"{repository.slug}{where}: {said}."))
    on_release = [(repository.name, root)] if outcome.on_release else []
    if not skip_plugin and not adoption_cli.update_plugins(on_release, version):
        raise typer.Exit(1)


@app.command("lint-common-pins")
def lint_common_pins_cmd(ctx: typer.Context) -> None:
    """
    Fail when the project's pins on iglootools/common disagree or adopt would miss one.

    Finds every pin on common in the files git tracks, spelled any way, and fails when
    `repo adopt-common` would not move one, when two name different releases, when a SHA
    pin lacks its `# vX.Y.Z` comment, or when they disagree with what uv.lock resolved.
    Runs offline, as the `lint-common-pins` task it is named after does in `lint`.
    """
    ensure(ctx, (requirements.GIT,))
    linted = pins.lint(invocation(ctx).root)
    for issue in linted.issues:
        warn(marked(Mark.FAILED, issue))
    if linted.issues:
        raise typer.Exit(1)
    if not linted.count:
        say("No pins on iglootools/common.")
        return
    checked = " and uv.lock" if linted.locked else ""
    say(
        marked(
            Mark.OK,
            f"{linted.count} pins on iglootools/common, all at v{linted.release}"
            f"{checked}.",
        ),
    )


@app.command("lint-setup")
def lint_setup_cmd(ctx: typer.Context) -> None:
    """
    Fail when the project's own files break a rule of the project-setup guidelines.

    Reads mise.toml and its file tasks, pyproject.toml, .gitignore, renovate.json and
    .claude/settings.json: the task families, one-command tasks, tools run through
    uv, the Python version settings, ty and ruff, the build pins, the ignored
    files, the shared Renovate presets and the plugins. Silence a finding with a
    comment giving the reason: `# iglootools: ignore=<rule> <reason>`. Runs offline,
    as the `lint-setup` task it is named after does in `lint`.
    """
    ensure(ctx, (requirements.GIT,))
    findings = setup_cli.lint_project(invocation(ctx).root)
    for finding in findings:
        say(setup_cli.format_finding(finding))
    if findings:
        raise typer.Exit(1)
    say(marked(Mark.OK, "The project follows the project-setup guidelines."))


SHORT_SHA = 12
"""How many characters of a commit's hash name it in a finding."""

_COMMIT_MESSAGES = {
    commitlint.CommitRule.CONVENTIONAL_COMMIT: (
        "is no Conventional Commit: start it with a type git.md lists, as in"
        " `feat: ...` or `fix(scope): ...`"
    ),
    commitlint.CommitRule.UNFOLDED_FIXUP: (
        "is a fixup left unfolded: fold it into the commit it corrects"
        " (`git rebase -i --autosquash`)"
    ),
    commitlint.CommitRule.DOCS_PUBLISHED: (
        "changes what the project publishes to its users as `docs:`, which releases"
        " nothing: type it `feat:` for new content or `fix:` for a correction"
    ),
    commitlint.CommitRule.BREAKING_BEFORE_1: (
        "marks itself breaking before 1.0.0: drop the `!` and the `BREAKING CHANGE:`"
        " footer, and say what broke in the body"
    ),
    commitlint.CommitRule.SUBJECT_LENGTH: (
        f"is longer than {commitlint.SUBJECT_MAX_LENGTH} characters: say it in fewer"
        " words, and move the detail to the body"
    ),
    commitlint.CommitRule.SUBJECT_PERIOD: "ends with a period: drop it",
}


def format_commit_finding(finding: commitlint.CommitFinding) -> str:
    """Return the line reporting *finding*, as `sha: subject message [rule]`."""
    return (
        f"{finding.sha[:SHORT_SHA]}: {finding.subject!r}"
        f" {_COMMIT_MESSAGES[finding.rule]} [{finding.rule}]"
    )


def _base(root: Path, base: str | None) -> str | None:
    """Return where the branch left *base*, by default origin's default branch."""
    if base is None:
        try:
            base = local.git(root, "rev-parse", "--abbrev-ref", "origin/HEAD").strip()
        except GitStepError:
            base = "origin/main"
    try:
        return local.git(root, "merge-base", base, "HEAD").strip()
    except GitStepError:
        return None


@app.command("lint-commits")
def lint_commits_cmd(
    ctx: typer.Context,
    *,
    base: Annotated[
        str | None,
        typer.Option(
            "--base",
            metavar="REF",
            help="Check the commits since the branch left REF, by default origin's"
            " default branch.",
        ),
    ] = None,
    published: Annotated[
        list[str] | None,
        typer.Option(
            "--published",
            metavar="GLOB",
            help="Treat the files matching GLOB, relative to the project root, as what"
            " the project publishes to its users, such as a website's pages"
            " (`content/**`): a `docs:` commit changing one fails. Repeat for several;"
            " [tool.iglootools.git] published lists the project's own.",
        ),
    ] = None,
) -> None:
    """
    Fail when a commit of the branch breaks a rule of git.md for its message.

    Reads the commits since the branch left the default branch, merges left out: each
    subject must be a Conventional Commit of a type git.md lists, no fixup may be left
    unfolded, before the project releases 1.0.0 no commit may mark itself breaking, and
    no `docs:` commit may change a file --published names.
    Passes with a note when the base is not in the checkout, as in a shallow clone.
    Runs offline, as the `lint-commits` task it is named after does in `lint`.
    """
    ensure(ctx, (requirements.GIT,))
    root = invocation(ctx).root
    start = _base(root, base)
    if start is None:
        say(f"No {base or 'origin/HEAD'} in this checkout, so no commits to check.")
        return
    log = local.git(
        root,
        "log",
        "--no-merges",
        "--name-only",
        f"--format={commitlint.LOG_FORMAT}",
        f"{start}..HEAD",
    )
    commits = commitlint.parse_log(log)
    tags = local.git(root, "tag", "--merged", "HEAD").split()
    findings = commitlint.check_commits(
        commits,
        stable=commitlint.is_stable(tags),
        published=[*tool_settings(ctx).published, *(published or [])],
    )
    for finding in findings:
        say(format_commit_finding(finding))
    if findings:
        raise typer.Exit(1)
    say(marked(Mark.OK, f"{len(commits)} commit(s) follow the git guidelines."))


def _regenerate(ctx: typer.Context, lock: locks.Lock) -> None:
    """Regenerate *lock* at --root, then say which of its files changed."""
    ensure(ctx, (requirements.GIT, requirements.MISE))
    root = invocation(ctx).root
    files = locks.FILES[lock]
    if not (root / files.manifest).is_file():
        warn(f"No {files.manifest} at {root}, so no {lock} lock to regenerate.")
        raise typer.Exit(2)
    tool = "mise" if lock == locks.Lock.MISE else _mise_tool(root, locks.TOOLS[lock])
    python = (
        _mise_which(root, "python")
        if lock in (locks.Lock.UV, locks.Lock.BUILD)
        else None
    )
    command = locks.lock_command(lock, tool, ctx.args)
    status = locks.run_in(
        command,
        root,
        locks.lock_environment(lock, os.environ, python),
        _build_requirements_or_exit(root) if lock == locks.Lock.BUILD else None,
    )
    if status != 0:
        warn(f"{' '.join(command)} exited {status}.")
        raise typer.Exit(1)
    changed = locks.changed_files(
        local.git(root, "status", "--porcelain", "--", *files.written),
    )
    if not changed:
        say(marked(Mark.OK, f"{files.written[0]} was already up to date."))
        return
    say(marked(Mark.OK, f"Regenerated: {', '.join(changed)}. Stage and commit them."))


def _mise_which(root: Path, tool: str) -> str | None:
    """Return the path of mise's *tool* for *root*, None when it has none installed."""
    found = capture(["mise", "which", tool], root)
    path = found.stdout.strip()
    return path if found.returncode == 0 and path else None


def _mise_tool(root: Path, tool: str) -> str:
    """Return the path of mise's *tool* for *root*, or exit 1 saying to install it."""
    path = _mise_which(root, tool)
    if path is None:
        warn(f"mise has no {tool} installed for {root}: run `mise install` first.")
        raise typer.Exit(1)
    return path


@app.command("lock-mise", hidden=True, context_settings=build_cli.EXTRA_ARGS)
def lock_mise_cmd(ctx: typer.Context) -> None:
    """
    Regenerate mise.lock from mise.toml, as the shared lock regenerator does on CI.

    Runs `mise lock` in place, without MISE_PYTHON_VERSION, which mise would lock
    instead of the pinned Python, and lists what changed: mise.lock, and the dependency
    locks of npm tools under .mise/locks/, which must be committed with it. Arguments
    after the command go to `mise lock`.
    """
    _regenerate(ctx, locks.Lock.MISE)


@app.command("lock-uv", hidden=True, context_settings=build_cli.EXTRA_ARGS)
def lock_uv_cmd(ctx: typer.Context) -> None:
    """
    Regenerate uv.lock from pyproject.toml, on mise's Python.

    Runs mise's uv by its path, so mise's [deps] auto-sync installs nothing, with
    UV_PYTHON set to mise's Python unless the environment sets it, and downloads
    turned off. Arguments after the command go to `uv lock`, such as
    `--upgrade-package <name>`.
    """
    _regenerate(ctx, locks.Lock.UV)


@app.command("lock-build", hidden=True, context_settings=build_cli.EXTRA_ARGS)
def lock_build_cmd(ctx: typer.Context) -> None:
    """
    Regenerate build-constraints.txt from build-constraint-dependencies, with hashes.

    Runs mise's uv by its path, as lock-uv does, compiling the pins in pyproject.toml's
    `[tool.uv] build-constraint-dependencies` with the hash of every file each one
    publishes, which `iglootools python build` then requires. Arguments after the
    command go to `uv pip compile`.
    """
    _regenerate(ctx, locks.Lock.BUILD)


@app.command("lock-build-check", hidden=True)
def lock_build_check_cmd(ctx: typer.Context) -> None:
    """
    Fail when build-constraints.txt differs from what lock-build would write.

    Compiles the pins into a scratch file and compares it with the committed one, so
    the check never writes to the project.
    """
    ensure(ctx, (requirements.GIT, requirements.MISE))
    root = invocation(ctx).root
    committed = root / locks.BUILD_CONSTRAINTS
    if not committed.is_file():
        warn(f"No {locks.BUILD_CONSTRAINTS} at {root}: run `mise run lock-build`.")
        raise typer.Exit(1)
    tool = _mise_tool(root, "uv")
    env = locks.lock_environment(
        locks.Lock.BUILD,
        os.environ,
        _mise_which(root, "python"),
    )
    with tempfile.TemporaryDirectory() as scratch:
        fresh = Path(scratch) / locks.BUILD_CONSTRAINTS
        status = locks.run_in(
            locks.build_lock_command(tool, str(fresh)),
            root,
            env,
            _build_requirements_or_exit(root),
        )
        if status != 0:
            warn(f"uv pip compile exited {status}.")
            raise typer.Exit(1)
        if fresh.read_text(encoding="utf-8") != committed.read_text(encoding="utf-8"):
            warn(
                f"{locks.BUILD_CONSTRAINTS} is out of date with"
                " build-constraint-dependencies: run `mise run lock-build`.",
            )
            raise typer.Exit(1)
    say(marked(Mark.OK, f"{locks.BUILD_CONSTRAINTS} is up to date."))


def _build_requirements_or_exit(root: Path) -> str:
    """Return the build constraints pyproject.toml pins, or exit 2 when it pins none."""
    try:
        return locks.build_requirements(
            (root / "pyproject.toml").read_text(encoding="utf-8"),
        )
    except locks.NoBuildConstraintsError:
        warn("pyproject.toml has no [tool.uv] build-constraint-dependencies to lock.")
        raise typer.Exit(2) from None


@app.command("lock-pnpm", hidden=True, context_settings=build_cli.EXTRA_ARGS)
def lock_pnpm_cmd(ctx: typer.Context) -> None:
    """
    Regenerate pnpm-lock.yaml from package.json, installing nothing.

    Runs mise's pnpm by its path with `install --lockfile-only`, which writes the lock
    alone and leaves node_modules as it is. Arguments after the command go to pnpm.
    """
    _regenerate(ctx, locks.Lock.PNPM)


def _this_repository(ctx: typer.Context) -> tuple[GitHub, OrganizationRepository, Path]:
    """
    Return a GitHub client, the repository checked out at --root, and its checkout.

    The repository is the checkout's origin; exits 2 when that is no GitHub
    repository, and 1 when GitHub cannot describe it.
    """
    ensure(ctx, requirements.GITHUB)
    root = invocation(ctx).root
    repository, github = github_session(ctx, None)
    try:
        return github, get_repository(github, repository), root
    except GitHubError as error:
        warn(f"{repository.slug}: {error.detail}")
        raise typer.Exit(1) from None


@app.command("sync")
def sync_cmd(
    ctx: typer.Context,
    *,
    skip_plugins: Annotated[bool, workspace_options.SKIP_PLUGINS_OPTION] = False,
    skip_install: Annotated[bool, workspace_options.SKIP_INSTALL_OPTION] = False,
    force: Annotated[bool, workspace_options.FORCE_OPTION] = False,
    verbose: Annotated[bool, workspace_options.VERBOSE_OPTION] = False,
    dry_run: Annotated[bool, workspace_options.DRY_RUN_OPTION] = False,
) -> None:
    """
    Bring this checkout in line with GitHub, as workspace sync does for every one.

    Fetches, then switches to the default branch from any branch, warning when the
    branch it leaves has not merged, which is kept; leaves a checkout with uncommitted
    changes where it is, unless --force, which stashes them first and says how to get
    them back; fast-forwards it where safe and checks it matches origin's; deletes
    every branch whose latest pull request merged, on GitHub and locally; runs mise
    install and mise deps install, so its tools and dependencies match what it now pins
    (--skip-install leaves them); and installs or updates the Claude Code plugins the
    project enables.
    Marks the repository, with its warnings and problems; with --verbose, also what was
    done, the branches kept and the other worktrees. Fails if there was any problem.
    """
    ensure(ctx, requirements.WORKSPACE_MISE)
    github, repository, root = _this_repository(ctx)
    with spinning(f"Syncing {repository.name}"):
        fetched = None if dry_run else clone.fetch_origin(root)
        synced = (
            []
            if fetched
            else [
                sync.sync_one(
                    root,
                    repository,
                    github,
                    force=force,
                    dry_run=dry_run,
                    install=not skip_install,
                    tools=workspace_run.captured(
                        workspace_run.child_environment(os.environ),
                    ),
                ),
            ]
        )
    cloned = [
        clone.CloneResult(
            repository.name,
            clone.CloneAction.FAILED if fetched else clone.CloneAction.FETCHED,
            fetched,
        ),
    ]
    plugin_sync = (
        plugins.PluginSync([], [])
        if skip_plugins
        else workspace_sync.bring_plugins_up_to_date(
            [(repository.name, root)],
            root,
            dry_run=dry_run,
        )
    )
    if not workspace_sync.print_sync(
        toolchain.SetupResult(),
        cloned,
        synced,
        plugin_sync,
        verbose=verbose,
        dry_run=dry_run,
    ):
        raise typer.Exit(1)


@app.command("status")
def status_cmd(
    ctx: typer.Context,
    *,
    fetch: Annotated[bool, workspace_options.FETCH_OPTION] = True,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    Show where this repository stands, as workspace status does for every one.

    The branch the checkout is on, its uncommitted changes, its default branch's
    commits ahead of and behind origin's, its other local branches and worktrees, and
    its open pull requests, Renovate's among them. Changes nothing but fetched refs.
    Fails if the status could not be read.
    """
    github, repository, root = _this_repository(ctx)
    with spinning(f"Reading the status of {repository.name}"):
        found = status.read_status(root, repository, github, fetch=fetch)
    match output:
        case OutputFormat.JSON:
            emit(json.dumps(dataclasses.asdict(found), indent=2), file)
        case OutputFormat.HUMAN:
            workspace_status.print_status([found], file)
    if found.problem:
        raise typer.Exit(1)


@app.command("renovate")
def renovate_cmd(
    ctx: typer.Context,
    *,
    merge_them: Annotated[bool, dependencies_cli.MERGE_OPTION] = False,
    dry_run: Annotated[bool, workspace_options.DRY_RUN_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    List this repository's open Renovate and Dependabot pull requests, and merge them.

    As workspace renovate does for every repository: each comes with the
    dependencies it updates and what merge-when-green would do next, and --merge
    merges every one it would not refuse, once its checks pass, one after the other.
    Fails if one could not be read, or was not merged.
    """
    github, repository, _ = _this_repository(ctx)
    with spinning(
        f"Reading the Renovate and Dependabot pull requests of {repository.name}",
    ):
        pulls, problem = dependencies_cli.renovate_pulls(github, repository)
    match output:
        case OutputFormat.JSON:
            emit(
                json.dumps([dependencies_cli.pull_json(p) for p in pulls], indent=2),
                file,
            )
        case OutputFormat.HUMAN:
            dependencies_cli.print_pulls(pulls, file)
    for line in [
        problem,
        *(f"#{p.number}: {p.error.detail}" for p in pulls if p.error),
    ]:
        if line:
            warn(marked(Mark.FAILED, line))
    merged = (
        dependencies_cli.merge_pulls(github, pulls, dry_run=dry_run)
        if merge_them
        else True
    )
    if problem or any(p.error for p in pulls) or not merged:
        raise typer.Exit(1)


@app.command("github-settings")
def github_settings_cmd(
    ctx: typer.Context,
    repo: Annotated[str | None, REPO_OPTION] = None,
    *,
    dry_run: Annotated[bool, workspace_options.DRY_RUN_OPTION] = False,
    audit: Annotated[bool, github_cli.AUDIT_OPTION] = False,
    output: OUTPUT_OPTION = OutputFormat.HUMAN,
    file: FILE_OPTION = None,
) -> None:
    """
    Apply the GitHub settings every iglootools repository shares, to this one.

    The default branch and release tag rulesets, Dependabot alerts and security
    updates, private vulnerability reporting and a read-only workflow token, set where
    they differ; and checks, without changing them, the Renovate lock secrets and the
    organization's Renovate apps. What differs between repositories is read from the
    default branch: the jobs preflight.yml requires, and the release tag prefixes in
    pyproject.toml's [tool.iglootools.github]. Needs admin on the repository. With
    --dry-run, changes nothing and fails if anything differs, which makes it the check
    that the settings are in place. --audit also prints the gh commands that would
    apply the fixes, for applying them yourself.
    """
    ensure(ctx, requirements.GITHUB)
    repository, github = github_session(ctx, repo)
    with spinning(f"Reading the GitHub settings of {repository.name}"):
        reviewed = [settings.review(github, repository)]
        organization = settings.check_organization(github, repository.owner)
    if not github_cli.finish_settings(
        reviewed,
        organization,
        dry_run=dry_run,
        audit=audit,
        output=output,
        file=file,
        github=github,
    ):
        raise typer.Exit(1)


@app.command("prune-branches")
def prune_branches_cmd(
    ctx: typer.Context,
    *,
    verbose: Annotated[bool, workspace_options.VERBOSE_OPTION] = False,
    dry_run: Annotated[bool, workspace_options.DRY_RUN_OPTION] = False,
) -> None:
    """
    Delete every merged branch of this repository, on GitHub and locally.

    As workspace prune-branches does for every one, and sync does without moving the
    default branch: fetches, leaves a clean checkout on a merged branch for the default
    branch, removes the worktrees Claude Code's agents left with nothing unmerged, and
    deletes every branch whose latest pull request merged. Keeps the default branch,
    protected branches, branches with an open pull request, branches whose latest pull
    request was closed without merging, branches that never had one, such as gh-pages,
    and a local branch with commits the default branch lacks. Marks the repository,
    with its warnings and problems; with --verbose, also what was deleted and the
    branches kept. Fails if there was any problem.
    """
    github, repository, root = _this_repository(ctx)
    with spinning(f"Pruning {repository.name}"):
        pruned = workspace_prune.prune_checkout(
            root,
            repository,
            github,
            dry_run=dry_run,
        )
    if not workspace_sync.print_sync(
        toolchain.SetupResult(),
        [],
        [pruned],
        plugins.PluginSync([], []),
        verbose=verbose,
        dry_run=dry_run,
        did="pruned",
    ):
        raise typer.Exit(1)


@app.command("merge-when-green")
def merge_when_green(
    ctx: typer.Context,
    pr: Annotated[int, typer.Argument(help="Number of the pull request.", min=1)],
    repo: Annotated[str | None, REPO_OPTION] = None,
    timeout: Annotated[
        int,
        typer.Option(help="Give up after this many seconds.", min=1),
    ] = 1800,
    *,
    keep_branch: Annotated[
        bool,
        typer.Option("--keep-branch", help="Do not delete the branch."),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Say what it would do, and stop."),
    ] = False,
) -> None:
    """
    Merge a pull request once every check has passed, then delete its branch.

    Waits until every check on the head commit has reported, including the ones a
    ruleset requires that have not started yet. Run from a clone, it first waits for
    GitHub to report the commit last pushed from it, so a run right after a force-push
    never judges the previous head. Refuses when a check fails or GitHub blocks the
    merge for another reason. Merges with a merge commit, deletes the branch
    on GitHub, and, when the checkout has it, locally too. Run from a linked worktree
    whose base another checkout has, it detaches the worktree, fast-forwards the base
    there if safe, and prints the command that removes the worktree.
    """
    ensure(ctx, requirements.GITHUB)
    repository, github = github_session(ctx, repo)
    if dry_run:
        _preview_merge(github, repository, pr, delete_branch=not keep_branch)
        return
    try:
        outcome = merge.merge_when_green(
            github,
            repository,
            pr,
            sleep=time.sleep,
            now=time.monotonic,
            report=lambda event: say(
                f"{repository.slug}#{pr}: {github_output.format_event(event)}",
            ),
            timeout=timeout,
            delete_branch=not keep_branch,
            expected_head=_pushed_head(ctx, github, repository, pr),
        )
    except GitHubError as error:
        warn(f"{repository.slug}#{pr}: {error.detail}")
        raise typer.Exit(1) from None
    if not outcome.merged:
        said = github_output.format_merge_outcome(outcome)
        warn(f"{repository.slug}#{pr}: not merged, {said}.")
        raise typer.Exit(1)
    say(f"{repository.slug}#{pr}: {github_output.format_merge_outcome(outcome)}.")
    if outcome.branch_deleted:
        say(f"Deleted {outcome.pull.head_ref} on GitHub.")
    if outcome.branch_deleted and _is_origin(ctx, repository):
        tidy_checkout(
            invocation(ctx).root,
            outcome.pull.head_ref,
            outcome.pull.base_ref,
        )


def _preview_merge(
    github: GitHub,
    repository: Repository,
    pr: int,
    *,
    delete_branch: bool,
) -> None:
    try:
        found = merge.preview(github, repository, pr, delete_branch=delete_branch)
    except GitHubError as error:
        warn(f"{repository.slug}#{pr}: {error.detail}")
        raise typer.Exit(1) from None
    for line in github_output.format_merge_preview(found):
        say(f"[dry-run] {repository.slug}#{pr}: {line}")
    if found.verdict.action == merge.Action.REFUSE:
        raise typer.Exit(1)


def _is_origin(ctx: typer.Context, repository: Repository) -> bool:
    """Whether the checkout under --root is a clone of *repository*."""
    try:
        return origin_repository(invocation(ctx).root) == repository
    except GitHubError:
        return False


def tidy_checkout(root: Path, branch: str, base: str) -> None:
    """
    Leave and delete the merged *branch* in the checkout at *root*, saying so.

    In a linked worktree whose *base* another checkout has, the worktree is detached
    instead, *base* is fast-forwarded where that checkout has it, if safe, and the
    command that removes the worktree is printed: it has nothing left to work on.
    """
    cleanup = local.clean_local(root, branch, base)
    match cleanup.left:
        case local.LeaveAction.SWITCHED:
            say(f"Switched to an up-to-date {base}.")
        case local.LeaveAction.DETACHED:
            say(
                f"Detached this worktree at origin/{base}:"
                f" {cleanup.base_checkout} has {base} checked out.",
            )
        case local.LeaveAction.NOT_ON_BRANCH | local.LeaveAction.FAILED:
            pass
    if cleanup.deleted:
        say(f"Deleted the local {branch}.")
    if cleanup.stderr:
        warn(f"Local cleanup stopped: {cleanup.stderr}")
    if cleanup.left is local.LeaveAction.DETACHED:
        said = github_output.format_fast_forward(
            base,
            worktree.fast_forward_where_safe(root, base),
        )
        say(f"In {cleanup.base_checkout}: {said}.")
        top = local.git(root, "rev-parse", "--show-toplevel").strip()
        say(f"Remove this worktree with: git worktree remove {top}")


def _pushed_head(
    ctx: typer.Context,
    github: GitHub,
    repository: Repository,
    pr: int,
) -> str | None:
    """Return the commit this clone last pushed to *pr*'s branch; None from another."""
    if not _is_origin(ctx, repository):
        return None
    branch = merge.fetch_pull(github, repository, pr).head_ref
    return local.resolve_pushed_head(invocation(ctx).root, branch)
