"""dprint's and rumdl's configuration (formatting.md)."""

from collections.abc import Mapping, Sequence
from pathlib import PurePosixPath

from iglootools.standards.setup.findings import SetupFinding, SetupRule
from iglootools.standards.setup.fixes import AddItem, RemoveItem, SetValue
from iglootools.standards.setup.model import DPRINT, RUMDL, Project, table
from iglootools.standards.setup.rules.values import line_of, mapping, strings

DPRINT_PLUGINS = ("json", "toml", "yaml", "dockerfile")
"""What dprint formats: every format with no formatter of its own (formatting.md)."""


DPRINT_FOREIGN_PLUGINS = ("markdown", "ruff")
"""The formats another tool owns: rumdl formats Markdown, and ruff Python."""


DPRINT_OWN_STYLE = (".mise/locks/", "pnpm-lock.yaml", "package-lock.json")
"""What another tool rewrites in its own style, which dprint must leave alone."""


RUMDL_MD013 = (("reflow", True), ("code-blocks", False), ("headings", False))
"""The settings of rumdl's MD013 every project changes, and their values."""


FRONT_MATTER_MARKDOWN = (
    "skills/**/SKILL.md",
    "agents/*.md",
    ".claude/skills/**/SKILL.md",
    ".claude/agents/*.md",
)
"""Claude Code's skills and agents, which open with front matter and no heading."""


CLI_REFERENCE = "docs/cli-reference.md"
"""Where `iglootools repo docs cli` writes the CLI reference, unless configured."""


def check_dprint(project: Project) -> list[SetupFinding]:
    """
    Check that dprint formats what nothing else does, and leaves the rest alone.

    Its plugins cover JSON, TOML, YAML and Dockerfiles, and none Markdown or Python;
    its `excludes` name the files another tool rewrites in its own style.
    """
    if project.dprint is None:
        return []
    config = mapping(project.dprint)
    plugins = [name.lower() for name in strings(config.get("plugins"))]
    excludes = {_pattern(entry) for entry in strings(config.get("excludes"))}
    lines = project.dprint_lines
    return [
        *(
            SetupFinding(
                DPRINT,
                line_of(lines, '"plugins"'),
                SetupRule.DPRINT_CONFIG,
                f"no {kind} plugin",
                expected="dprint config add",
            )
            for kind in DPRINT_PLUGINS
            if not any(kind in plugin for plugin in plugins)
        ),
        *(
            SetupFinding(
                DPRINT,
                line_of(lines, plugin),
                SetupRule.DPRINT_CONFIG,
                plugin,
                fix=RemoveItem(("plugins",), plugin),
            )
            for plugin in strings(config.get("plugins"))
            if any(kind in plugin.lower() for kind in DPRINT_FOREIGN_PLUGINS)
        ),
        *(
            SetupFinding(
                DPRINT,
                line_of(lines, '"excludes"'),
                SetupRule.DPRINT_CONFIG,
                f"{path} is not excluded",
                fix=AddItem(("excludes",), path),
            )
            for path in DPRINT_OWN_STYLE
            if _is_tracked(project, path) and _pattern(path) not in excludes
        ),
    ]


def _pattern(entry: str) -> str:
    """Return a path pattern without what spells the same files differently."""
    return entry.removeprefix("./").removesuffix("/**").strip("/")


def _is_tracked(project: Project, path: str) -> bool:
    """Whether git tracks *path*, or a file under it when it ends with `/`."""
    if path.endswith("/"):
        return any(name.startswith(path) for name in project.tracked)
    return path in project.tracked


def check_rumdl(project: Project) -> list[SetupFinding]:
    """
    Check rumdl's three changed defaults, and what it must leave alone.

    Skills and agents open with front matter, not a heading (MD041); the generated CLI
    reference is its generator's to format.
    """
    if project.rumdl is None:
        return []
    md013 = table(project.rumdl, "MD013")
    lines = project.rumdl_lines
    return [
        *(
            SetupFinding(
                RUMDL,
                line_of(lines, key),
                SetupRule.RUMDL_CONFIG,
                f"MD013 {key}",
                expected=str(value).lower(),
                fix=SetValue(("MD013", _spelling(md013, key)), value),
            )
            for key, value in RUMDL_MD013
            if md013.get(key, md013.get(key.replace("-", "_"))) is not value
        ),
        *(
            SetupFinding(
                RUMDL,
                line_of(lines, "[per-file-ignores]"),
                SetupRule.RUMDL_CONFIG,
                f"{path} is not exempt from MD041",
                fix=AddItem(
                    (
                        "per-file-ignores",
                        next(p for p in FRONT_MATTER_MARKDOWN if _matches(path, [p])),
                    ),
                    "MD041",
                ),
            )
            for path in sorted(project.tracked)
            if _matches(path, FRONT_MATTER_MARKDOWN)
            and not _ignores_md041(project.rumdl, path)
        ),
        *(
            SetupFinding(
                RUMDL,
                line_of(lines, "exclude"),
                SetupRule.RUMDL_CONFIG,
                f"{reference} is not excluded",
                fix=AddItem(("global", "exclude"), reference),
            )
            for reference in [_cli_reference(project)]
            if reference in project.tracked
            and not _matches(
                reference,
                [*strings(table(project.rumdl, "global").get("exclude"))],
            )
        ),
    ]


def _spelling(settings: Mapping[str, object], key: str) -> str:
    """Return how *settings* spells *key*, which rumdl reads with `-` or `_`."""
    underscored = key.replace("-", "_")
    return underscored if underscored in settings else key


def _cli_reference(project: Project) -> str:
    configured = table(project.pyproject, "tool", "iglootools", "docs").get(
        "cli-reference",
    )
    return configured if isinstance(configured, str) else CLI_REFERENCE


def _matches(path: str, patterns: Sequence[str]) -> bool:
    """Whether *path* is one of *patterns*, a file a glob matches, or under a dir."""
    pure = PurePosixPath(path)
    return any(
        path == pattern.strip("/")
        or path.startswith(pattern.rstrip("/") + "/")
        or pure.full_match(pattern)
        for pattern in patterns
    )


def _ignores_md041(rumdl: Mapping[str, object], path: str) -> bool:
    ignores = table(rumdl, "per-file-ignores")
    return any(
        "MD041" in strings(rules) and _matches(path, [pattern])
        for pattern, rules in ignores.items()
    )
