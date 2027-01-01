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
"""

import re
import subprocess
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from iglootools.commonpins import references
from iglootools.standards.githubworkflows.callers import (
    TEMPLATE_NAMES,
    TEMPLATES,
    Facts,
    Template,
    wanted,
)
from iglootools.standards.githubworkflows.misepin import mise_version
from iglootools.standards.githubworkflows.rendering import (
    APT_SLOT,
    MISE_SLOT,
    WORKFLOWS_DIR,
    GenerateError,
    GenerateErrorKind,
    Pin,
    render,
)

_APT_PACKAGES = re.compile(r"^[ \t]*apt-packages:", re.MULTILINE)


@dataclass(frozen=True)
class Generated:
    """A workflow as generated, and as it stands: None when the project lacks it."""

    path: Path
    """Relative to the root."""
    text: str
    current: str | None

    @property
    def changed(self) -> bool:
        """Tell whether writing it would change the file."""
        return self.text != self.current


def plan(
    facts: Facts,
    *,
    pin: Pin | None,
    currents: dict[str, str],
    others: Sequence[str],
) -> list[Generated | GenerateError]:
    """
    Return every workflow *facts* call for, as generated and as it stands.

    *currents* holds the generated workflows the project has, by file name, and
    *others* the text of every workflow it tracks, to find a mise version in. A
    workflow that cannot be generated is returned as the error saying why: it pins
    mise and none of the project's workflows pins a version, or it is demo.yml, which
    passes system packages that `[tool.iglootools.demo] apt-packages` does not name.
    Raises GenerateError when `hand-written` names a workflow common does not generate.
    """
    unknown = sorted(set(facts.hand_written) - TEMPLATE_NAMES)
    if unknown:
        raise GenerateError(GenerateErrorKind.UNKNOWN_HAND_WRITTEN, unknown[0])
    return [
        _generate(
            template,
            facts,
            pin=pin,
            current=currents.get(template.name),
            others=others,
        )
        for template in wanted(facts)
    ]


def _generate(
    template: Template,
    facts: Facts,
    *,
    pin: Pin | None,
    current: str | None,
    others: Sequence[str],
) -> Generated | GenerateError:
    text = template.text()
    mise = mise_version(current, others)
    if MISE_SLOT in text and mise is None:
        return GenerateError(GenerateErrorKind.NO_MISE_VERSION, template.name)
    if (
        facts.demo_apt_packages is None
        and APT_SLOT in text
        and _APT_PACKAGES.search(current or "")
    ):
        return GenerateError(GenerateErrorKind.UNSET_APT_PACKAGES, template.name)
    return Generated(
        WORKFLOWS_DIR / template.name,
        render(
            template,
            pin=pin,
            mise=mise,
            apt_packages=facts.demo_apt_packages,
            link_paths=facts.link_paths,
        ),
        current,
    )


def tracked_files(root: Path) -> frozenset[str]:
    """Return the files git tracks under *root*, relative to it."""
    listed = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return frozenset(filter(None, listed.stdout.split("\0")))


def resolve_pin(root: Path, *, is_common: bool) -> Pin | None:
    """
    Return the release *root* calls the shared workflows at: None in common itself.

    It is the release uv.lock resolved the iglootools command to, which
    `lint-common-pins` keeps in step with every other pin on common. Raises
    GenerateError(NO_PIN) when uv.lock is missing or does not lock the command.
    """
    if is_common:
        return None
    uv_lock = root / "uv.lock"
    found = (
        references.locked(uv_lock.read_text(encoding="utf-8"))
        if uv_lock.is_file()
        else None
    )
    if found is None:
        raise GenerateError(GenerateErrorKind.NO_PIN, "uv.lock")
    return Pin(found.version, found.sha)


def generate(
    root: Path,
    facts: Facts,
    *,
    pin: Pin | None,
) -> list[Generated | GenerateError]:
    """
    Return every workflow *facts* call for in *root*, as generated and as it stands.

    Raises GenerateError as plan() does.
    """
    workflows = sorted(
        path
        for path in facts.tracked
        if Path(path).parent == WORKFLOWS_DIR and path.endswith((".yml", ".yaml"))
    )
    existing = {
        template.name: root / WORKFLOWS_DIR / template.name for template in TEMPLATES
    }
    texts = {
        Path(path).name: (root / path).read_text(encoding="utf-8") for path in workflows
    }
    # A generated workflow counts before it is first written, as when a project is new.
    check_retried(
        facts.retried,
        {template.name: template.text() for template in wanted(facts)} | texts,
    )
    return plan(
        facts,
        pin=pin,
        currents={
            name: path.read_text(encoding="utf-8")
            for name, path in existing.items()
            if path.is_file()
        },
        others=list(texts.values()),
    )


_SCHEDULE = re.compile(r"^[ \t]+schedule:[ \t]*(?:#.*)?$", re.MULTILINE)


def check_retried(retried: Iterable[str], texts: Mapping[str, str]) -> None:
    """
    Check that each workflow *retried* names runs on a schedule.

    *texts* maps the file name of each of the project's workflows to its text. Raises
    GenerateError(UNSCHEDULED_RETRY) for the first that has no schedule or no file: its
    policy would never apply, without a word.
    """
    for name in retried:
        file = f"{name}.yml"
        if _SCHEDULE.search(texts.get(file, "")) is None:
            raise GenerateError(GenerateErrorKind.UNSCHEDULED_RETRY, file)


def write(root: Path, generated: Sequence[Generated]) -> list[Path]:
    """Write each of *generated* that changes its file; return their paths."""
    changed = [workflow for workflow in generated if workflow.changed]
    for workflow in changed:
        path = root / workflow.path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(workflow.text, encoding="utf-8")
    return [workflow.path for workflow in changed]
