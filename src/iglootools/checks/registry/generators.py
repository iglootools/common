"""What generates part of a project's files, and which files each writes."""

from iglootools.checks.model import Context, Files
from iglootools.checks.registry.declare import MARKDOWN
from iglootools.githubworkflows import generate


def workflow_facts(context: Context) -> generate.Facts:
    """Return what decides which workflows the project generates from common's."""
    return generate.Facts(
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
    """Return each generator that applies: name, what, arguments, files it writes."""
    workflows = generate.wanted(workflow_facts(context))
    architecture = context.root / "docs/architecture.md"
    cli_reference = (
        context.tool.get("iglootools", {})
        .get("docs", {})
        .get(
            "cli-reference",
            "docs/cli-reference.md",
        )
    )
    return [
        (
            "mise-tasks",
            "the iglootools tasks in mise.toml",
            ("repo", "mise-tasks"),
            Files(("mise.toml",)),
        ),
        *(
            [
                (
                    "workflows",
                    "the workflows generated from iglootools/common's templates",
                    ("github-workflows", "generate"),
                    Files(
                        tuple(
                            (generate.WORKFLOWS_DIR / template.name).as_posix()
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
                    ("docs", "cli"),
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
                    ("docs", "depgraph"),
                    Files(("docs/architecture.md",)),
                ),
            ]
            if context.builds_package
            and architecture.is_file()
            and "<!-- BEGIN MODULE OVERVIEW" in architecture.read_text(encoding="utf-8")
            else []
        ),
        *(
            [
                (
                    "usage-table",
                    "the command table in guidelines/iglootools-usage.md",
                    ("common", "usage-table"),
                    Files(("guidelines/iglootools-usage.md",)),
                ),
                (
                    "settings-table",
                    "the settings table in guidelines/project-setup/iglootools-cli.md",
                    ("common", "settings-table"),
                    Files(("guidelines/project-setup/iglootools-cli.md",)),
                ),
                (
                    "rule-tables",
                    "the rule tables of the rule-level checks",
                    ("common", "rule-tables"),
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
                    ("common", "checked-by"),
                    Files(("guidelines/**/*.md",)),
                ),
                (
                    "project-hooks",
                    "the hooks in .claude/settings.json",
                    ("common", "project-hooks"),
                    Files((".claude/settings.json",)),
                ),
                (
                    "project-skills",
                    "the copies of the plugin's skills and agents under .claude/",
                    ("common", "project-skills"),
                    Files(
                        (".claude/skills/**", ".claude/agents/**", ".claude/audit/**"),
                    ),
                ),
            ]
            if context.is_common
            else []
        ),
        (
            "taskdocs",
            "the task reference in docs/building-and-testing.md",
            ("docs", "tasks"),
            Files(("docs/building-and-testing.md",)),
        ),
        (
            "toc",
            "the tables of contents in the Markdown",
            ("docs", "toc"),
            Files((MARKDOWN,), context.settings.toc_exclude),
        ),
    ]
