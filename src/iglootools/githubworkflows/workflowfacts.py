"""
The facts about a project's workflows that the iglootools workflow rules check.

jactionlint already parses every workflow to lint it, and `--export-facts` prints what
it found as versioned JSON, with a line for each part: triggers, jobs, steps, the inputs
of each action and reusable workflow. Reading those rather than parsing the YAML again
keeps one parser, and the one GitHub's own syntax is checked with. What the facts leave
out (the comments, and the script of a `run:` step) is read from the file's lines.
"""

import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NotRequired, TypedDict, cast


class _LocationFact(TypedDict):
    line: int


class _EventFact(TypedDict):
    name: str
    location: _LocationFact
    filters: NotRequired[dict[str, list[str]]]
    inputs: NotRequired[list[str]]


class _GroupFact(TypedDict):
    value: str


class _ConcurrencyFact(TypedDict):
    location: _LocationFact
    group: NotRequired[_GroupFact]
    cancel_in_progress: NotRequired[str]


class _ValueFact(TypedDict):
    value: str
    location: _LocationFact


class _InputFact(TypedDict):
    name: str
    value: str
    location: _LocationFact


class _UsesFact(TypedDict):
    uses: str
    inputs: NotRequired[list[_InputFact]]


class _StepFact(TypedDict):
    location: _LocationFact
    kind: str
    uses: NotRequired[_UsesFact]
    inputs: NotRequired[list[_InputFact]]


class _PermissionsFact(TypedDict):
    declared: NotRequired[bool]
    scopes: NotRequired[dict[str, str]]


class _JobFact(TypedDict):
    id: str
    location: _LocationFact
    steps: NotRequired[list[_StepFact]]
    uses: NotRequired[_UsesFact]
    effective_permissions: NotRequired[_PermissionsFact]


class _WorkflowFact(TypedDict):
    path: str
    parsed: bool
    name: NotRequired[_ValueFact]
    events: NotRequired[list[_EventFact]]
    callable: NotRequired[bool]
    concurrency: NotRequired[_ConcurrencyFact | None]
    permissions: NotRequired[_PermissionsFact | None]
    jobs: NotRequired[list[_JobFact]]


class _Facts(TypedDict):
    workflows: list[_WorkflowFact]


@dataclass(frozen=True)
class Input:
    """A `with:` input given to an action or a reusable workflow."""

    name: str
    value: str
    line: int


@dataclass(frozen=True)
class Step:
    """
    One step of a job.

    *uses* is the action's `owner/repo@ref`, None for a `run:` step, and *script* the
    lines of a `run:` step, comment lines left out, empty for an action.
    """

    line: int
    uses: str | None
    inputs: tuple[Input, ...]
    script: tuple[str, ...]

    def input(self, name: str) -> Input | None:
        """Return the input called *name*, None when the step does not give it."""
        return next((i for i in self.inputs if i.name == name), None)


@dataclass(frozen=True)
class Job:
    """
    One job of a workflow.

    *calls* is the reusable workflow a job calls (`uses:` at job level), None for a job
    that runs steps, and *call_inputs* what it passes under `with:`.
    """

    id: str
    line: int
    steps: tuple[Step, ...]
    calls: str | None
    call_inputs: tuple[Input, ...]
    permissions: tuple[tuple[str, str], ...] = ()
    """The scopes the job runs with, its own or the workflow's, `*` for all."""


@dataclass(frozen=True)
class Concurrency:
    """
    A workflow's `concurrency:`: its group, and whether it cancels the run in flight.

    *cancel_in_progress* is true only for a literal `cancel-in-progress: true`: an
    expression may cancel on some refs only, which no rule can judge.
    """

    group: str
    cancel_in_progress: bool
    line: int


@dataclass(frozen=True)
class PathFilter:
    """A trigger's `paths:` or `paths-ignore:` filter, at the trigger's line."""

    event: str
    key: str
    patterns: tuple[str, ...]
    line: int


PATH_FILTER_KEYS = ("paths", "paths-ignore")


@dataclass(frozen=True)
class Workflow:
    """
    One workflow file, as the rules see it.

    *lines* is the file's text, so the rules can read its comments; line numbers count
    from 1 throughout. *name_line* is that of `name:`, None when there is none.
    """

    path: Path
    name: str | None
    name_line: int | None
    events: frozenset[str]
    callable: bool
    jobs: tuple[Job, ...]
    lines: tuple[str, ...]
    concurrency: Concurrency | None = None
    pushes_main: bool = False
    """Whether a push to `main` starts the workflow."""
    push_paths: tuple[str, ...] | None = None
    """The `paths:` filter of the push trigger, None when it filters no paths."""
    permissions: tuple[tuple[str, str], ...] | None = None
    """The workflow-level `permissions:`, `(("*", "none"),)` for `{}`, None if unset."""
    dispatch_inputs: tuple[str, ...] = ()
    """The names of the inputs `workflow_dispatch` declares."""
    path_filters: tuple[PathFilter, ...] = ()
    """Every trigger's `paths:` and `paths-ignore:` filters."""


class WorkflowFactsError(Exception):
    """jactionlint could not export the facts of the workflows."""

    def __init__(self, command: Sequence[str], status: int, stderr: str) -> None:
        """Build the error from the command, its exit status and what it printed."""
        super().__init__(f"{' '.join(command)} exited {status}: {stderr.strip()}")
        self.command = tuple(command)
        self.status = status
        self.stderr = stderr


def export_facts_command(workflows: Sequence[Path]) -> list[str]:
    """Return the jactionlint command printing the facts of *workflows* as JSON."""
    return ["jactionlint", "--export-facts", "--no-online", *map(str, workflows)]


type RunFn = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]


def _run(command: Sequence[str], directory: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=directory,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def load_workflows(
    root: Path,
    workflows: Sequence[Path],
    *,
    run: RunFn = _run,
) -> list[Workflow]:
    """
    Return the facts of *workflows*, relative to *root*, leaving out unparsable ones.

    A workflow jactionlint cannot parse is left out: linting it reports why, and none of
    the rules can judge it. Raises FileNotFoundError when jactionlint is not installed,
    and WorkflowFactsError when it fails.
    """
    command = export_facts_command(workflows)
    completed = run(command, root)
    if completed.returncode != 0:
        raise WorkflowFactsError(command, completed.returncode, completed.stderr)
    texts = {path: (root / path).read_text(encoding="utf-8") for path in workflows}
    return parse_workflows(completed.stdout, texts)


def parse_workflows(facts: str, texts: Mapping[Path, str]) -> list[Workflow]:
    """
    Build the workflows from jactionlint's *facts* JSON and each file's text.

    *texts* maps each workflow's path, as the facts name it, to its content.
    """
    parsed: _Facts = cast("_Facts", json.loads(facts))
    return [
        _workflow(fact, tuple(texts[Path(fact["path"])].splitlines()))
        for fact in parsed["workflows"]
        if fact["parsed"]
    ]


def _workflow(fact: _WorkflowFact, lines: tuple[str, ...]) -> Workflow:
    name = fact.get("name")
    job_facts = fact.get("jobs", [])
    job_ends = _ends([job["location"]["line"] for job in job_facts], len(lines) + 1)
    return Workflow(
        path=Path(fact["path"]),
        name=name["value"] if name is not None else None,
        name_line=name["location"]["line"] if name is not None else None,
        events=frozenset(event["name"] for event in fact.get("events", [])),
        callable=fact.get("callable", False),
        jobs=tuple(
            _job(job, lines, end) for job, end in zip(job_facts, job_ends, strict=True)
        ),
        lines=lines,
        concurrency=_concurrency(fact.get("concurrency")),
        pushes_main=any(
            _pushes_main(event)
            for event in fact.get("events", [])
            if event["name"] == "push"
        ),
        push_paths=next(
            (
                tuple(paths)
                for event in fact.get("events", [])
                if event["name"] == "push"
                and (paths := event.get("filters", {}).get("paths")) is not None
            ),
            None,
        ),
        permissions=_scopes(fact.get("permissions")),
        dispatch_inputs=tuple(
            name
            for event in fact.get("events", [])
            if event["name"] == "workflow_dispatch"
            for name in event.get("inputs", [])
        ),
        path_filters=tuple(
            PathFilter(event["name"], key, tuple(patterns), event["location"]["line"])
            for event in fact.get("events", [])
            for key in PATH_FILTER_KEYS
            if (patterns := event.get("filters", {}).get(key)) is not None
        ),
    )


def _scopes(fact: _PermissionsFact | None) -> tuple[tuple[str, str], ...] | None:
    """Return the scopes *fact* declares, None when it declares none."""
    scopes = fact.get("scopes") if fact is not None else None
    return None if scopes is None else tuple(sorted(scopes.items()))


def _concurrency(fact: _ConcurrencyFact | None) -> Concurrency | None:
    if fact is None:
        return None
    group = fact.get("group")
    return Concurrency(
        group=group["value"] if group is not None else "",
        cancel_in_progress="cancel_in_progress" in fact
        and fact["cancel_in_progress"] == "true",
        line=fact["location"]["line"],
    )


def _pushes_main(event: _EventFact) -> bool:
    """
    Whether a `push` trigger fires for `main`.

    It does when its branches name `main` or a pattern matching every branch, or when
    it filters neither branches nor tags; a push filtered by tags alone is a tag push.
    """
    filters = event.get("filters", {})
    branches = filters.get("branches")
    if branches is not None:
        return any(branch in {"main", "*", "**"} for branch in branches)
    if "branches-ignore" in filters:
        return "main" not in filters["branches-ignore"]
    return "tags" not in filters and "tags-ignore" not in filters


def _job(fact: _JobFact, lines: tuple[str, ...], end: int) -> Job:
    step_facts = fact.get("steps", [])
    step_ends = _ends([step["location"]["line"] for step in step_facts], end)
    calls = fact.get("uses")
    effective_permissions = fact.get("effective_permissions")
    return Job(
        id=fact["id"],
        line=fact["location"]["line"],
        steps=tuple(
            _step(step, lines, step_end)
            for step, step_end in zip(step_facts, step_ends, strict=True)
        ),
        calls=calls["uses"] if calls is not None else None,
        call_inputs=_inputs(calls.get("inputs", []) if calls is not None else []),
        permissions=_scopes(effective_permissions) or (),
    )


def _step(fact: _StepFact, lines: tuple[str, ...], end: int) -> Step:
    uses = fact.get("uses")
    start = fact["location"]["line"]
    return Step(
        line=start,
        uses=uses["uses"] if uses is not None else None,
        inputs=_inputs(fact.get("inputs", [])),
        script=tuple(
            line for line in lines[start - 1 : end - 1] if not _is_comment(line)
        )
        if fact["kind"] == "run"
        else (),
    )


def _ends(starts: Sequence[int], end: int) -> list[int]:
    """Return where each part starting at *starts* ends: where the next one starts."""
    return [*starts[1:], end][: len(starts)]


def _inputs(facts: Sequence[_InputFact]) -> tuple[Input, ...]:
    return tuple(
        Input(name=i["name"], value=i["value"], line=i["location"]["line"])
        for i in facts
    )


def _is_comment(line: str) -> bool:
    return line.lstrip().startswith("#")
