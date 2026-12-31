"""What generates part of a project's files, and which files each writes."""

from iglootools.project.taskblock import BEGIN_PREFIX
from iglootools.standards.checks.model import Context, Files
from iglootools.standards.checks.registry.declare import MARKDOWN
from iglootools.standards.docs.taskdocs import TASK_DOCUMENT
from iglootools.standards.workflows import callers, rendering


def _holds(context: Context, path: str, marker: str) -> bool:
    """Tell whether the project's file at *path* exists and has *marker* in it."""
    file = context.root / path
    return file.is_file() and marker in file.read_text(encoding="utf-8")


def workflow_facts(context: Context) -> callers.Facts:
    """Return what decides which workflows the project generates from common's."""
    return callers.Facts(
        tracked=context.tracked,
        builds_package=context.builds_package,
        is_common=context.is_common,
        demo_script=context.settings.demo_script,
        demo_apt_packages=context.settings.demo_apt_packages,
        hand_written=context.settings.hand_written_workflows,
        link_paths=context.settings.link_paths,
        retried=tuple(policy.workflow for policy in context.settings.retries),
    )


def generators_of(context: Context) -> list[tuple[str, str, tuple[str, ...], Files]]:
    """
    Return each generator that applies: name, what, arguments, files it writes.

    One that fills part of a file applies where the file has the part's markers, so a
    project without the mise tasks, or their reference, is not asked for either.
    """
    workflows = callers.wanted(workflow_facts(context))
    cli_reference = (
        context.tool.get("iglootools", {})
        .get("docs", {})
        .get(
            "cli-reference",
            "docs/cli-reference.md",
        )
    )
    return [
        *(
            [
                (
                    "mise-tasks",
                    "the iglootools tasks in mise.toml",
                    ("repo", "checks", "mise-tasks"),
                    Files(("mise.toml",)),
                ),
            ]
            if _holds(context, "mise.toml", BEGIN_PREFIX)
            else []
        ),
        *(
            [
                (
                    "workflows",
                    "the workflows generated from iglootools/common's templates",
                    ("repo", "github-workflows", "generate"),
                    Files(
                        tuple(
                            (rendering.WORKFLOWS_DIR / template.name).as_posix()
                            for template in workflows
                        ),
                    ),
                ),
            ]
            if workflows
            else []
        ),
        *(
            [
                (
                    "clidocs",
                    "the CLI reference",
                    ("repo", "docs", "cli"),
                    Files((cli_reference,)),
                ),
            ]
            if context.builds_package and (context.root / cli_reference).is_file()
            else []
        ),
        *(
            [
                (
                    "depgraph",
                    "the module graph in docs/architecture.md",
                    ("repo", "docs", "depgraph"),
                    Files(("docs/architecture.md",)),
                ),
            ]
            if context.builds_package
            and _holds(context, "docs/architecture.md", "<!-- BEGIN MODULE OVERVIEW")
            else []
        ),
        *(
            [
                (
                    "usage-table",
                    "the command table in guidelines/iglootools-usage.md",
                    ("common", "guidelines", "usage-table"),
                    Files(("guidelines/iglootools-usage.md",)),
                ),
                (
                    "settings-table",
                    "the settings table in guidelines/project-setup/iglootools-cli.md",
                    ("common", "guidelines", "settings-table"),
                    Files(("guidelines/project-setup/iglootools-cli.md",)),
                ),
                (
                    "rule-tables",
                    "the rule tables of the rule-level checks",
                    ("common", "guidelines", "rule-tables"),
                    Files(
                        (
                            "guidelines/project-setup/iglootools-cli.md",
                            "guidelines/coding/git.md",
                            "guidelines/documentation/layout.md",
                            "guidelines/project-setup/workflows.md",
                            "guidelines/project-setup/python-tooling.md",
                        ),
                    ),
                ),
                (
                    "checked-by",
                    "the Checked by paragraphs of the guidelines' rules",
                    ("common", "guidelines", "checked-by"),
                    Files(("guidelines/**/*.md",)),
                ),
                (
                    "project-hooks",
                    "the hooks in .claude/settings.json",
                    ("common", "plugin", "project-hooks"),
                    Files((".claude/settings.json",)),
                ),
                (
                    "project-skills",
                    "the copies of the plugin's skills and agents under .claude/",
                    ("common", "plugin", "project-skills"),
                    Files(
                        (".claude/skills/**", ".claude/agents/**", ".claude/audit/**"),
                    ),
                ),
            ]
            if context.is_common
            else []
        ),
        *(
            [
                (
                    "taskdocs",
                    "the task reference in docs/building-and-testing.md",
                    ("repo", "docs", "tasks"),
                    Files((TASK_DOCUMENT.as_posix(),)),
                ),
            ]
            if _holds(context, TASK_DOCUMENT.as_posix(), "<!-- BEGIN TASKS")
            else []
        ),
        (
            "toc",
            "the tables of contents in the Markdown",
            ("repo", "docs", "toc"),
            Files((MARKDOWN,), context.settings.toc_exclude),
        ),
    ]
