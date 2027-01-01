"""
Which generated workflows a project gets.

That follows from its files (shared-workflows.md › Generate the shared workflows'
callers), less those it writes by hand, listed in
`[tool.iglootools.workflows] hand-written`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from importlib import resources


@dataclass(frozen=True)
class Facts:
    """What decides which workflows a project generates, and how."""

    tracked: frozenset[str]
    """The files git tracks, relative to the root."""
    builds_package: bool
    """Whether pyproject.toml builds a package, which the shared workflow releases."""
    is_common: bool
    """Whether the project is iglootools/common, which calls its own copies."""
    demo_script: str
    """The script `repo demo record` runs; a project that tracks it records a demo."""
    demo_apt_packages: tuple[str, ...] | None
    """The demo's system packages; None leaves the shared workflow's default."""
    hand_written: tuple[str, ...]
    """The generated workflows the project writes by hand instead, by file name."""
    link_paths: tuple[str, ...] | None = None
    """The globs the link checker checks; None leaves the shared workflow's default."""
    retried: tuple[str, ...] = ()
    """The workflows whose scheduled runs are retried, by name, without `.yml`."""


@dataclass(frozen=True)
class Template:
    """A workflow common generates: its file, when it applies, and its listing row."""

    name: str
    """Its file name under .github/workflows/, which is also the template's."""
    applies: Callable[[Facts], bool]
    row: str
    """Its row in the `## Workflows` table (workflows.md › List every workflow)."""

    def text(self) -> str:
        """Return the template, its values still slots."""
        template = resources.files("iglootools.standards.githubworkflows") / "templates"
        return (template / self.name).read_text(encoding="utf-8")


TEMPLATES = (
    Template(
        "check-links.yml",
        lambda _facts: True,
        "| `check-links.yml` | weekly, dispatched by hand | the shared"
        " `reusable-check-links.yml`, which keeps one issue open listing the broken"
        " links |",
    ),
    Template(
        "renovate-mise-lock.yml",
        lambda facts: "mise.lock" in facts.tracked,
        "| `renovate-mise-lock.yml` | pushes to `renovate/**` branches | the shared"
        " `reusable-renovate-mise-lock.yml`, which regenerates `mise.lock` and"
        " `uv.lock` and pushes them to the branch |",
    ),
    Template(
        "uv-dependency-submission.yml",
        lambda facts: "uv.lock" in facts.tracked,
        "| `uv-dependency-submission.yml` | pushes to `main` that change `uv.lock`,"
        " weekly, dispatched by hand | the shared"
        " `reusable-uv-dependency-submission.yml`, which submits `uv.lock` to the"
        " dependency graph so Dependabot raises alerts for it |",
    ),
    Template(
        "release.yml",
        lambda facts: facts.builds_package and not facts.is_common,
        "| `release.yml` | dispatched by hand | the shared `reusable-release.yml`,"
        " which tags the next version from the conventional commits and creates the"
        " GitHub release |",
    ),
    Template(
        "demo.yml",
        lambda facts: facts.demo_script in facts.tracked,
        "| `demo.yml` | a completed `release` run, `v*` tags, dispatched by hand | the"
        " shared `reusable-demo.yml`, which records the demo as the `demo-recording`"
        " artifact |",
    ),
    Template(
        "retry-scheduled-workflows.yml",
        lambda facts: bool(facts.retried),
        "| `retry-scheduled-workflows.yml` | every 3 hours, dispatched by hand | the"
        " shared `reusable-retry-scheduled-workflows.yml`, which runs again the"
        " failed scheduled runs, by type of failure, as"
        " `[tool.iglootools.workflows.retry]` says |",
    ),
)
"""Every workflow common generates, in the order they are listed."""


TEMPLATE_NAMES = frozenset(template.name for template in TEMPLATES)


def wanted(facts: Facts) -> list[Template]:
    """Return the templates *facts* call for, less those the project writes by hand."""
    return [
        template
        for template in TEMPLATES
        if template.applies(facts) and template.name not in facts.hand_written
    ]
