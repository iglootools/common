"""
Merge a pull request once every check has passed, then delete its branch.

The decision is a pure function of what GitHub reports (`assess`, and `assess_checks`
for the checks alone); the loop around it (`wait_for_verdict`) fetches and sleeps, and
`merge_when_green` acts. Each guard was earned:

- "No checks reported" means "not yet", never "nothing failed". GitHub registers check
  runs a few seconds after a push, so a loop that trusts an empty list merges too early.
  The checks a ruleset requires are waited for by name; in a repository that requires
  none, the first check is waited for during a settling period.
- Every check run on the head commit counts, not only the latest per name. Reopening a
  pull request starts a second run of the same workflow, and the ruleset waits for it.
- A workflow run that was cancelled for a newer one does not count. GitHub sometimes
  starts two runs for one push, and the workflow's concurrency group cancels the first.
  Its jobs then read as cancelled, and a job that sums them up as failed, whatever the
  second run finds. A cancelled run that nothing replaced still counts as failed.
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
- The merge names the head commit it assessed, so a push that lands in between is
  refused by GitHub rather than merged unchecked.
- The branch is deleted only after GitHub reports the pull request merged, and only when
  it belongs to the same repository. Deleting it earlier closes the pull request.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum, auto

from iglootools.github.client import GitHub, GitHubError, Json, Repository
from iglootools.versions import CommitSha

FAILED_CONCLUSIONS = frozenset(
    {
        "failure",
        "cancelled",
        "timed_out",
        "action_required",
        "stale",
        "startup_failure",
    },
)
FAILED_STATES = frozenset({"failure", "error"})
MERGEABLE_STATES = frozenset({"clean", "unstable", "has_hooks"})


@dataclass(frozen=True)
class Check:
    """
    A check run, or a commit status, on the pull request's head commit.

    *job* is the ID of the GitHub Actions job behind it, None for any other check.
    """

    name: str
    done: bool
    failed: bool
    job: int | None = None


@dataclass(frozen=True)
class WorkflowRun:
    """A run of a GitHub Actions workflow, and the check suite that holds its jobs."""

    suite: int
    workflow: int
    event: str
    branch: str
    number: int
    done: bool
    cancelled: bool

    def replaces(self, other: WorkflowRun) -> bool:
        """Tell whether this is a newer run of the same workflow, for the same event."""
        return self.number > other.number and (
            (self.workflow, self.event, self.branch)
            == (other.workflow, other.event, other.branch)
        )


@dataclass(frozen=True)
class PullRequest:
    """The parts of a pull request the merge decision reads."""

    number: int
    state: str
    merged: bool
    draft: bool
    mergeable_state: str
    head_sha: CommitSha
    head_ref: str
    head_repository: str
    base_ref: str
    base_repository: str

    @property
    def from_same_repository(self) -> bool:
        """Tell whether the head branch lives in the base repository, not a fork."""
        return self.head_repository == self.base_repository


class Action(StrEnum):
    """What merge_when_green does next: wait, merge, stop as done, or refuse."""

    WAIT = auto()
    MERGE = auto()
    DONE = auto()
    REFUSE = auto()


class VerdictKind(StrEnum):
    """Why merge_when_green takes the action it does."""

    ALREADY_MERGED = auto()
    CLOSED = auto()
    DRAFT = auto()
    STALE_HEAD = auto()
    CHECKS_FAILED = auto()
    CHECKS_NOT_STARTED = auto()
    CHECKS_PENDING = auto()
    NO_CHECKS_YET = auto()
    CHECKS_PASSED = auto()
    MERGEABILITY_UNKNOWN = auto()
    CLEARING_BLOCK = auto()
    BLOCKED = auto()
    BEHIND = auto()
    CONFLICTS = auto()
    NOT_MERGEABLE = auto()


@dataclass(frozen=True)
class Verdict:
    """
    The next action, why, and the values the reason names.

    *checks* are the checks that failed, have not started or are pending; *head* the
    pushed commit waited for; *base_ref* the branch the pull request merges into; and
    *mergeable_state* what GitHub reported, for a state no other kind covers.
    """

    action: Action
    kind: VerdictKind
    checks: tuple[str, ...] = ()
    head: str = ""
    base_ref: str = ""
    mergeable_state: str = ""


@dataclass(frozen=True)
class Waiting:
    """A progress event: merge_when_green waits on *pull*, as *verdict* says."""

    pull: int
    verdict: Verdict


type Report = Callable[[Waiting], None]
"""Receives each change in what merge_when_green waits for, as it happens."""


def assess(
    pull: PullRequest,
    checks: Sequence[Check],
    required: frozenset[str],
    *,
    settled: bool,
    block_settled: bool = True,
    expected_head: CommitSha | None = None,
) -> Verdict:
    """
    Decide what to do next, given the pull request and the checks on its head commit.

    *required* names the checks a ruleset requires. *settled* says whether the settling
    period has passed, after which a repository that requires no checks and reports none
    is taken to have none, and a head other than *expected_head* is taken as current.
    *block_settled* says whether a block that remains with every check green has
    outlasted its grace period; until then it is waited on.
    """
    match pull:
        case PullRequest(merged=True):
            return Verdict(Action.DONE, VerdictKind.ALREADY_MERGED)
        case PullRequest(state="closed"):
            return Verdict(Action.REFUSE, VerdictKind.CLOSED)
        case PullRequest(draft=True):
            return Verdict(Action.REFUSE, VerdictKind.DRAFT)
        case _:
            pass  # open and ready for review: the checks decide
    found = assess_checks(
        pull,
        checks,
        required,
        settled=settled,
        expected_head=expected_head,
    )
    if found.kind != VerdictKind.CHECKS_PASSED:
        return found
    match pull.mergeable_state:
        case state if state in MERGEABLE_STATES:
            return Verdict(Action.MERGE, VerdictKind.CHECKS_PASSED)
        case "unknown" | "":
            return Verdict(Action.WAIT, VerdictKind.MERGEABILITY_UNKNOWN)
        case "blocked" if not block_settled:
            return Verdict(Action.WAIT, VerdictKind.CLEARING_BLOCK)
        case "blocked":
            # Still blocked after the grace: a review or another rule GitHub will not
            # lift on its own.
            return Verdict(Action.REFUSE, VerdictKind.BLOCKED)
        case "behind":
            return Verdict(Action.REFUSE, VerdictKind.BEHIND, base_ref=pull.base_ref)
        case "dirty":
            return Verdict(Action.REFUSE, VerdictKind.CONFLICTS, base_ref=pull.base_ref)
        case other:
            return Verdict(
                Action.REFUSE,
                VerdictKind.NOT_MERGEABLE,
                mergeable_state=other,
            )


def assess_checks(
    pull: PullRequest,
    checks: Sequence[Check],
    required: frozenset[str],
    *,
    settled: bool,
    expected_head: CommitSha | None = None,
) -> Verdict:
    """
    Decide whether the checks on the pull request's head commit have passed.

    Reads nothing about whether it may merge, and is done once every check has passed.
    The parameters are those of `assess`.
    """
    names = {check.name for check in checks}
    failed = tuple(sorted({check.name for check in checks if check.failed}))
    pending = tuple(sorted({check.name for check in checks if not check.done}))
    missing = tuple(sorted(required - names))
    if expected_head is not None and pull.head_sha != expected_head and not settled:
        return Verdict(Action.WAIT, VerdictKind.STALE_HEAD, head=expected_head)
    if failed:
        return Verdict(Action.REFUSE, VerdictKind.CHECKS_FAILED, failed)
    if settled and pull.mergeable_state == "dirty" and (missing or not checks):
        return Verdict(Action.REFUSE, VerdictKind.CONFLICTS, base_ref=pull.base_ref)
    if missing:
        return Verdict(Action.WAIT, VerdictKind.CHECKS_NOT_STARTED, missing)
    if pending:
        return Verdict(Action.WAIT, VerdictKind.CHECKS_PENDING, pending)
    if not checks and not settled:
        return Verdict(Action.WAIT, VerdictKind.NO_CHECKS_YET)
    return Verdict(Action.DONE, VerdictKind.CHECKS_PASSED)


def _full_name(repo: Json) -> str:
    """Return the `owner/name` of a pull's head repository; empty once it is deleted."""
    return str(repo["full_name"]) if repo else ""


def parse_pull(data: Json) -> PullRequest:
    """Parse GitHub's JSON for a pull request."""
    head, base = data["head"], data["base"]
    return PullRequest(
        number=data["number"],
        state=data["state"],
        merged=bool(data.get("merged")),
        draft=bool(data.get("draft")),
        mergeable_state=data.get("mergeable_state") or "",
        head_sha=CommitSha(head["sha"]),
        head_ref=head["ref"],
        head_repository=_full_name(head.get("repo")),
        base_ref=base["ref"],
        base_repository=base["repo"]["full_name"],
    )


def parse_workflow_runs(data: Json) -> list[WorkflowRun]:
    """Parse GitHub's JSON for the workflow runs of a commit."""
    return [
        WorkflowRun(
            suite=run["check_suite_id"],
            workflow=run["workflow_id"],
            event=run["event"],
            branch=run.get("head_branch") or "",
            number=run["run_number"],
            done=run["status"] == "completed",
            cancelled=run.get("conclusion") == "cancelled",
        )
        for run in data.get("workflow_runs", [])
    ]


def parse_checks(
    check_runs: Json,
    combined_status: Json,
    workflow_runs: Sequence[WorkflowRun] = (),
) -> list[Check]:
    """
    Parse a commit's check runs and its combined status into one list of checks.

    Leaves out the jobs of each of *workflow_runs* that was cancelled for a newer one.
    The failed jobs of a replaced run that has not ended count as pending: only its end
    says whether they failed or the run was being cancelled.
    """
    replaced = {
        run.suite: run
        for run in workflow_runs
        if any(other.replaces(run) for other in workflow_runs)
    }
    runs = [
        _parse_check_run(run, replaced.get(suite))
        for run in check_runs.get("check_runs", [])
        if (suite := _suite_of(run)) not in replaced or not replaced[suite].cancelled
    ]
    statuses = [
        Check(
            name=status["context"],
            done=status["state"] != "pending",
            failed=status["state"] in FAILED_STATES,
        )
        for status in combined_status.get("statuses", [])
    ]
    return runs + statuses


def _parse_check_run(data: Json, replaced: WorkflowRun | None) -> Check:
    """Parse a check run, a job of the *replaced* workflow run if there is one."""
    failed = data.get("conclusion") in FAILED_CONCLUSIONS
    undecided = failed and replaced is not None and not replaced.done
    return Check(
        name=data["name"],
        done=data["status"] == "completed" and not undecided,
        failed=failed and not undecided,
        job=_job_of(data),
    )


def _job_of(check_run: Json) -> int | None:
    """Return the ID of a check run's GitHub Actions job, None from another app."""
    match check_run:
        case {"id": int(job), "app": {"slug": "github-actions"}}:
            # GitHub gives a job and its check run the same ID.
            return job
        case _:
            return None


def _suite_of(check_run: Json) -> int | None:
    """Return the ID of a check run's suite, None when GitHub names none."""
    match check_run:
        case {"check_suite": {"id": int(suite)}}:
            return suite
        case _:
            return None


def parse_required(rules: Json) -> frozenset[str]:
    """Return the names of the checks a branch's rules require."""
    return frozenset(
        check["context"]
        for rule in rules
        if rule.get("type") == "required_status_checks"
        for check in rule.get("parameters", {}).get("required_status_checks", [])
    )


def fetch_pull(github: GitHub, repository: Repository, number: int) -> PullRequest:
    """Fetch pull request *number* from GitHub."""
    return parse_pull(github.get(f"/repos/{repository.slug}/pulls/{number}"))


def fetch_checks(github: GitHub, repository: Repository, sha: CommitSha) -> list[Check]:
    """
    Fetch every check run and commit status on commit *sha*.

    Fetches its workflow runs too, but only when a check failed: they decide nothing
    else, and each request counts against the rate limit.
    """
    base = f"/repos/{repository.slug}/commits/{sha}"
    check_runs = github.get(f"{base}/check-runs?per_page=100")
    status = github.get(f"{base}/status")
    checks = parse_checks(check_runs, status)
    if not any(check.failed for check in checks):
        return checks
    workflow_runs = github.get(
        f"/repos/{repository.slug}/actions/runs?head_sha={sha}&per_page=100",
    )
    return parse_checks(check_runs, status, parse_workflow_runs(workflow_runs))


def fetch_required(
    github: GitHub,
    repository: Repository,
    branch: str,
) -> frozenset[str]:
    """
    Return the checks the rulesets on *branch* require; none without rulesets.

    A private repository on a free plan answers 403 or 404: it has no rulesets to read.
    """
    try:
        return parse_required(
            github.get(f"/repos/{repository.slug}/rules/branches/{branch}"),
        )
    except GitHubError as error:
        if error.status in (403, 404):
            return frozenset()
        raise


class OutcomeKind(StrEnum):
    """How merge_when_green ended."""

    MERGED = auto()
    ALREADY_MERGED = auto()
    REFUSED = auto()
    NOT_REPORTED_MERGED = auto()
    TIMED_OUT = auto()


@dataclass(frozen=True)
class Outcome:
    """
    How merge_when_green ended, the pull request, and whether its branch went.

    *verdict* is the last assessment, for a refusal or a timeout: why it stopped, or
    what it was still waiting for.
    """

    kind: OutcomeKind
    pull: PullRequest
    verdict: Verdict | None = None
    branch_deleted: bool = False

    @property
    def merged(self) -> bool:
        """Tell whether the pull request is merged, by this run or an earlier one."""
        return self.kind in (OutcomeKind.MERGED, OutcomeKind.ALREADY_MERGED)


@dataclass(frozen=True)
class Preview:
    """
    What a run would do first: the pull request, its verdict, and the branch cleanup.

    *deletes_branch* says whether a run that merges would then delete the branch.
    """

    pull: PullRequest
    verdict: Verdict
    deletes_branch: bool


def preview(
    github: GitHub,
    repository: Repository,
    number: int,
    *,
    delete_branch: bool = True,
) -> Preview:
    """
    One assessment of *number*, without waiting or acting: what a run would do first.

    Checks that have not started count as not started, so a pull request whose checks
    GitHub has not registered yet reads as "would wait", never as "would merge".
    """
    pull = fetch_pull(github, repository, number)
    required = fetch_required(github, repository, pull.base_ref)
    checks = fetch_checks(github, repository, pull.head_sha)
    return Preview(
        pull,
        assess(pull, checks, required, settled=False, block_settled=False),
        deletes_branch=delete_branch and pull.from_same_repository,
    )


@dataclass(frozen=True)
class Look:
    """What one look at a pull request found: its state, its checks, the verdict."""

    pull: PullRequest
    checks: tuple[Check, ...]
    verdict: Verdict

    @property
    def failed(self) -> tuple[Check, ...]:
        """Return the checks that failed, by name."""
        failed = (check for check in self.checks if check.failed)
        return tuple(sorted(failed, key=lambda check: check.name))


def look_at_checks(github: GitHub, repository: Repository, number: int) -> Look:
    """
    Look at *number*'s checks once, without waiting: what `wait_for_verdict` sees first.

    Checks that have not started count as not started, as they do for `preview`.
    """
    pull = fetch_pull(github, repository, number)
    required = fetch_required(github, repository, pull.base_ref)
    checks = tuple(fetch_checks(github, repository, pull.head_sha))
    return Look(pull, checks, assess_checks(pull, checks, required, settled=False))


def wait_for_verdict(
    github: GitHub,
    repository: Repository,
    number: int,
    *,
    checks_only: bool,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    report: Report,
    timeout: float = 1800,
    first_interval: float = 30,
    interval: float = 60,
    settle: float = 60,
    block_grace: float = 60,
    expected_head: CommitSha | None = None,
) -> Look:
    """
    Look at *number* until there is nothing left to wait for, and return the last look.

    Its verdict says to wait only when *timeout* passed first. *checks_only* decides
    from the checks alone (`assess_checks`), not from whether it may merge (`assess`).
    *expected_head* is the commit the caller last pushed to the branch, when it knows
    it: GitHub's head is not trusted until it matches, or the settling period passes.
    Polls *first_interval* after the first look, then every *interval*: most checks take
    a minute or more, so polling faster only spends API requests, which several runs in
    parallel share under one rate limit.
    """
    start = now()
    pull = fetch_pull(github, repository, number)
    required = fetch_required(github, repository, pull.base_ref)
    last: Verdict | None = None
    green_but_blocked_since: float | None = None
    waited = False
    while True:
        checks = tuple(fetch_checks(github, repository, pull.head_sha))
        settled = now() - start >= settle
        verdict = (
            assess_checks(
                pull,
                checks,
                required,
                settled=settled,
                expected_head=expected_head,
            )
            if checks_only
            else assess(
                pull,
                checks,
                required,
                settled=settled,
                block_settled=green_but_blocked_since is not None
                and now() - green_but_blocked_since >= block_grace,
                expected_head=expected_head,
            )
        )
        if verdict.kind != VerdictKind.CLEARING_BLOCK:
            green_but_blocked_since = None
        elif green_but_blocked_since is None:
            green_but_blocked_since = now()
        if verdict.action != Action.WAIT or now() - start >= timeout:
            return Look(pull, checks, verdict)
        if verdict != last:
            report(Waiting(number, verdict))
            last = verdict
        sleep(interval if waited else first_interval)
        waited = True
        pull = fetch_pull(github, repository, number)


def merge_when_green(
    github: GitHub,
    repository: Repository,
    number: int,
    *,
    sleep: Callable[[float], None],
    now: Callable[[], float],
    report: Report,
    timeout: float = 1800,
    first_interval: float = 30,
    interval: float = 60,
    settle: float = 60,
    block_grace: float = 60,
    delete_branch: bool = True,
    expected_head: CommitSha | None = None,
) -> Outcome:
    """
    Wait for *number*'s checks, merge it with a merge commit, and delete its branch.

    Waits as `wait_for_verdict` does, with the same parameters. Returns without merging
    when a check fails, GitHub refuses, or *timeout* passes.
    """
    look = wait_for_verdict(
        github,
        repository,
        number,
        checks_only=False,
        sleep=sleep,
        now=now,
        report=report,
        timeout=timeout,
        first_interval=first_interval,
        interval=interval,
        settle=settle,
        block_grace=block_grace,
        expected_head=expected_head,
    )
    match look.verdict.action:
        case Action.DONE:
            return _cleaned(
                github,
                repository,
                look.pull,
                OutcomeKind.ALREADY_MERGED,
                delete_branch=delete_branch,
            )
        case Action.REFUSE:
            return Outcome(OutcomeKind.REFUSED, look.pull, look.verdict)
        case Action.WAIT:
            return Outcome(OutcomeKind.TIMED_OUT, look.pull, look.verdict)
        case Action.MERGE:
            _merge(github, repository, look.pull)
            merged = fetch_pull(github, repository, number)
            if not merged.merged:
                return Outcome(OutcomeKind.NOT_REPORTED_MERGED, merged)
            return _cleaned(
                github,
                repository,
                merged,
                OutcomeKind.MERGED,
                delete_branch=delete_branch,
            )


def _merge(github: GitHub, repository: Repository, pull: PullRequest) -> None:
    github.request(
        "PUT",
        f"/repos/{repository.slug}/pulls/{pull.number}/merge",
        {"merge_method": "merge", "sha": pull.head_sha},
    )


def _cleaned(
    github: GitHub,
    repository: Repository,
    pull: PullRequest,
    kind: OutcomeKind,
    *,
    delete_branch: bool,
) -> Outcome:
    if not (delete_branch and pull.from_same_repository):
        return Outcome(kind, pull)
    try:
        github.request(
            "DELETE",
            f"/repos/{repository.slug}/git/refs/heads/{pull.head_ref}",
        )
    except GitHubError as error:
        # 422 or 404: already gone, for instance deleted by the repository's setting.
        if error.status not in (404, 422):
            raise
    return Outcome(kind, pull, branch_deleted=True)
