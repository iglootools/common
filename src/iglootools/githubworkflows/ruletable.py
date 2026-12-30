"""
The rules `github-workflows lint` checks, with the sections they enforce.

`iglootools common rule-tables` generates its table in the guidelines from these rows.
Each note is the table's cell as written, its links' targets `({0})`, `({1})` and
so on, the rules in their order.
"""

from iglootools.githubworkflows.workflowrules.model import WorkflowRule
from iglootools.rules import CodeRow, section

WORKFLOW_RULE_ROWS: tuple[CodeRow, ...] = (
    CodeRow(
        (WorkflowRule.WORKFLOW_NAME,),
        (
            section(
                "guidelines/project-setup/workflows.md",
                "Name every workflow after its own file",
            ),
        ),
        "[Name every workflow after its own file]({0})",
    ),
    CodeRow(
        (WorkflowRule.WORKFLOW_DESCRIPTION,),
        (
            section(
                "guidelines/project-setup/workflows.md",
                "Say what each workflow does in a comment under `name:`",
            ),
        ),
        "[Say what each workflow does]({0})",
    ),
    CodeRow(
        (
            WorkflowRule.CI_SECTION_MISSING,
            WorkflowRule.WORKFLOW_UNLISTED,
            WorkflowRule.LISTED_WORKFLOW_MISSING,
        ),
        (
            section(
                "guidelines/project-setup/workflows.md",
                "List every workflow in `docs/continuous-integration.md`",
            ),
        ),
        "[List every workflow]({0})",
    ),
    CodeRow(
        (
            WorkflowRule.JOB_NAME,
            WorkflowRule.ONE_CI_TASK,
        ),
        (
            section(
                "guidelines/project-setup/workflows.md",
                "Name each job after the task it runs, without `ci-`",
            ),
            section(
                "guidelines/project-setup/workflows.md",
                "Keep workflows thin: set up the toolchain, then run one `ci-*` task",
            ),
        ),
        "[Name each job after the task it runs]({0}), [one `ci-*` task]({1})",
    ),
    CodeRow(
        (WorkflowRule.MISE_VERSION_PIN,),
        (
            section(
                "guidelines/project-setup/workflows.md",
                (
                    "Pin the mise version in every `jdx/mise-action` step, under a `# "
                    "renovate:` marker"
                ),
            ),
        ),
        "[Pin the mise version]({0})",
    ),
    CodeRow(
        (WorkflowRule.MISE_INSTALL_ENV,),
        (
            section(
                "guidelines/project-setup/workflows.md",
                "Pair `install: false` with `env: false`",
            ),
        ),
        "[Pair `install: false` with `env: false`]({0})",
    ),
    CodeRow(
        (
            WorkflowRule.MANUAL_DISPATCH,
            WorkflowRule.DISPATCH_HINT,
        ),
        (
            section(
                "guidelines/project-setup/workflows.md",
                "Allow manual dispatch, except where it reaches production",
            ),
        ),
        "[Allow manual dispatch]({0})",
    ),
    CodeRow(
        (WorkflowRule.CONCURRENCY_MAIN,),
        (
            section(
                "guidelines/project-setup/workflows.md",
                "Supersede runs that can be redone, but never a push to `main`",
            ),
        ),
        "[Supersede runs that can be redone, but never a push to `main`]({0})",
    ),
    CodeRow(
        (WorkflowRule.REUSABLE_CONCURRENCY,),
        (
            section(
                "guidelines/project-setup/shared-workflows.md",
                "Keep triggers and concurrency in the caller",
            ),
        ),
        "[Keep triggers and concurrency in the caller]({0})",
    ),
    CodeRow(
        (WorkflowRule.VERSION_INPUT,),
        (
            section(
                "guidelines/project-setup/shared-workflows.md",
                "Pass the mise version as an input named `version`",
            ),
        ),
        "[Pass the mise version as an input named `version`]({0})",
    ),
    CodeRow(
        (WorkflowRule.UV_LOCKED,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                (
                    "Assert the lock in CI with `UV_LOCKED=1` and in `lint` with `uv "
                    "lock --check`"
                ),
            ),
        ),
        "[Assert the lock in CI with `UV_LOCKED=1`]({0}), in a project with `uv.lock`",
    ),
    CodeRow(
        (WorkflowRule.RELEASE_QUEUE,),
        (
            section(
                "guidelines/project-setup/workflows.md",
                "Queue runs whose partial state cannot be redone",
            ),
        ),
        (
            "[Queue runs whose partial state cannot be redone]({0}), in a workflow that"
            " publishes to PyPI, calls the shared release workflow, or runs "
            "`ci-release`, `ci-publish` or `ci-deploy`"
        ),
    ),
    CodeRow(
        (WorkflowRule.RELEASE_DRY_RUN,),
        (
            section(
                "guidelines/project-setup/workflows.md",
                "Offer a dry run on every workflow that cuts a release",
            ),
        ),
        (
            "[Offer a dry run on every workflow that cuts a release]({0}), in a "
            "workflow with `workflow_dispatch` that calls the shared release workflow "
            "or runs `ci-release`"
        ),
    ),
    CodeRow(
        (WorkflowRule.TRUSTED_PUBLISHING,),
        (
            section(
                "guidelines/project-setup/pypi-publishing.md",
                "Publish with trusted publishing, never an API token",
            ),
        ),
        "[Publish with trusted publishing, never an API token]({0})",
    ),
    CodeRow(
        (WorkflowRule.RELEASE_CHECKOUT,),
        (
            section(
                "guidelines/project-setup/pypi-publishing.md",
                "Check out the released commit, with its history and tags",
            ),
        ),
        "[Check out the released commit, with its history and tags]({0})",
    ),
    CodeRow(
        (WorkflowRule.SHARED_WORKFLOW_TAG,),
        (
            section(
                "guidelines/project-setup/shared-workflows.md",
                "Pin `uses:` to the commit a `v*` tag names",
            ),
        ),
        (
            "[Pin `uses:` to the commit a `v*` tag names]({0}): the trailing comment "
            "names the plain `v*` tag"
        ),
    ),
    CodeRow(
        (WorkflowRule.SHARED_WORKFLOW_USED,),
        (
            section(
                "guidelines/project-setup/shared-workflows.md",
                "Call the shared link checker instead of copying it",
            ),
            section(
                "guidelines/project-setup/shared-workflows.md",
                "Call the shared lock regenerator on Renovate branches",
            ),
            section(
                "guidelines/project-setup/shared-workflows.md",
                "Submit a uv project's dependency graph through the shared workflow",
            ),
        ),
        (
            "[Call the shared link checker instead of copying it]({0}), [the lock "
            "regenerator]({1}) where there is a `mise.lock`, and [the dependency graph "
            "submission]({2}) where there is a `uv.lock`; reported at "
            "`.github/workflows`, with no comment to silence it"
        ),
    ),
    CodeRow(
        (WorkflowRule.PATH_FILTER,),
        (
            section(
                "guidelines/project-setup/workflows.md",
                "Filter no trigger that runs the checks by path",
            ),
        ),
        (
            "[Filter no trigger that runs the checks by path]({0}), reported at the "
            "trigger"
        ),
    ),
    CodeRow(
        (WorkflowRule.DEPENDENCY_SUBMISSION,),
        (
            section(
                "guidelines/project-setup/shared-workflows.md",
                "Submit a uv project's dependency graph through the shared workflow",
            ),
        ),
        (
            "[The caller of the dependency graph submission]({0}) runs on a push to "
            "`main` that changes `uv.lock` and on a schedule, grants `contents: write` "
            "on its job and nothing at workflow level, and holds no other job"
        ),
    ),
)
