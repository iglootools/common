# Cross-Cutting Concerns

The concerns that reach every part of a system, whichever files a change
touches, and where the guidelines stand on each: the principle in
[philosophy.md](../philosophy.md), and the rules that put it into practice so
far.

**This is a work in progress.** Several concerns have a principle and no rules
yet, and some have neither. We build on this document as we identify better
practices: a concern gains rules in the guideline whose trigger covers them, and
this map gains a link. A concern whose rules outgrow a line here gets a file of
its own in this directory, listed in its [index](README.md).

| Concern | Understand why | Know the rules so far |
|---|---|---|
| Error handling | [Errors as first-class values](../philosophy.md#errors-as-first-class-values) | [general.md › Errors](../coding/general.md#errors), [cli.md › Report errors at the CLI edge](../coding/cli.md#report-errors-and-choose-the-exit-code-only-at-the-cli-edge), [python.md › Errors](../coding/python.md#errors) |
| Presentation and escaping | [Presentation at the edges](../philosophy.md#presentation-at-the-edges) | [general.md › The Core and Its Edges](../coding/general.md#the-core-and-its-edges), [cli.md › Layers](../coding/cli.md#layers), [python.md › Console Output](../coding/python.md#console-output) |
| Testing | [Test behavior, not implementation](../philosophy.md#test-behavior-not-implementation) | [testing.md](../coding/testing.md) |
| Time and ambient state | [Explicit over implicit](../philosophy.md#explicit-over-implicit) | [general.md › Pass the clock, the environment and configuration in](../coding/general.md#pass-the-clock-the-environment-and-configuration-in), [general.md › Use UTF-8 and UTC everywhere](../coding/general.md#use-utf-8-and-utc-everywhere) |
| Security | [Security as a default, not a phase](../philosophy.md#security-as-a-default-not-a-phase) | [general.md › Never store a secret in cleartext](../coding/general.md#never-store-a-secret-in-cleartext-keep-it-in-the-environments-secret-store), [general.md › Keep secrets out of logs, output and history](../coding/general.md#keep-secrets-out-of-logs-output-and-history), secret scanning and push protection in [repository.md](../project-setup/repository.md#apply-the-shared-github-settings-with-iglootools); CI and publishing: [workflows.md](../project-setup/workflows.md) (least-privilege `permissions`, actions pinned by SHA), [pypi-publishing.md › Publish with trusted publishing](../project-setup/pypi-publishing.md#publish-with-trusted-publishing-never-an-api-token), [repository.md › Protect the default branch and release tags](../project-setup/repository.md#protect-the-default-branch-and-release-tags) |
| Dependencies and supply chain | [Reproducible environments](../philosophy.md#reproducible-environments) | [general.md › Version Management](../coding/general.md#version-management), [dependency-automation.md](../project-setup/dependency-automation.md), [python-tooling.md › Target the latest stable Python, unless others install the package](../project-setup/python-tooling.md#target-the-latest-stable-python-unless-others-install-the-package) |
| Observability and logging | [Observability is not optional](../philosophy.md#observability-is-not-optional), [Make everything inspectable](../philosophy.md#make-everything-inspectable) | what never goes in a log: [general.md › Keep secrets out of logs, output and history](../coding/general.md#keep-secrets-out-of-logs-output-and-history) |
| Operations: running, changing and recovering a system | [Observability is not optional](../philosophy.md#observability-is-not-optional), [Automate the toil](../philosophy.md#automate-the-toil) | runbooks as [writing.md › How-to guide](../documentation/writing.md#how-to-guide) (destructive steps marked, recovery given), settings kept as commands in [continuous-integration.md › Record repository settings as commands](../documentation/documents/continuous-integration.md#record-repository-settings-as-commands-in-one-place), recovering a release in [pypi-publishing.md › When a publish fails](../project-setup/pypi-publishing.md#when-a-publish-fails) |
| Destructive operations and dry-run | [Correctness over convenience](../philosophy.md#correctness-over-convenience) | destructive operations behind explicit opt-in: [general.md › Keep riskier changes structurally apart](../coding/general.md#keep-riskier-changes-structurally-apart); dry runs from a plan: [general.md › Decide a plan, then carry it out](../coding/general.md#decide-a-plan-then-carry-it-out), [cli.md › Offer `--dry-run`](../coding/cli.md#offer---dry-run-on-every-command-that-changes-data-or-runs-long) |
| Failure of external calls: timeouts, retries | [Assume failure in distributed systems](../philosophy.md#assume-failure-in-distributed-systems) | [general.md › Bound every network operation with a timeout](../coding/general.md#bound-every-network-operation-with-a-timeout-and-retry-only-where-the-context-calls-for-it) |
| Idempotency and recovery | [Event-driven, append-only, replayable](../philosophy.md#event-driven-append-only-replayable) | [general.md › Make operations idempotent](../coding/general.md#make-operations-idempotent-and-leave-state-consistent-when-one-fails-partway) |
| Interfaces and the CLI | [Task-driven interfaces, not CRUD](../philosophy.md#task-driven-interfaces-not-crud) | [cli.md](../coding/cli.md) |
| Architecture and boundaries | [High cohesion, low coupling](../philosophy.md#high-cohesion-low-coupling--at-every-boundary) | [general.md › Keep cohesion high and coupling low](../coding/general.md#keep-cohesion-high-and-coupling-low-at-every-level), [python.md › Module Boundaries](../coding/python.md#module-boundaries) |
| Performance | none yet | none yet |
| Configuration: format, validation, precedence | none yet | none yet |

Not covered at all yet: accessibility, internationalization, privacy and
personal data, concurrency.

The audit already checks several of these concerns, under the categories in
[review/audit.md](../review/audit.md#categories), including where no rule exists
yet: `SEC`, `PERF` and `OPS`. Writing those rules down is the next step for
this document.
