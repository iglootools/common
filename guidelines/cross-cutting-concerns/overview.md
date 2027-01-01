# Cross-Cutting Concerns

The concerns that reach every part of a system, whichever files a change
touches, and where the guidelines stand on each: the principle in
[philosophy.md](../philosophy.md), and the rules that put it into practice so
far.

**This is a work in progress.** Several concerns have a principle and no rules
yet, and some have neither. Write a new rule in the guideline whose trigger
covers it, and link it here. A concern whose rules outgrow a line here gets a
file of its own in this directory, listed in its [index](README.md).

| Concern | Understand why | Know the rules so far |
|---|---|---|
| Error handling | [Errors as first-class values](../philosophy.md#errors-as-first-class-values) | [error-handling.md](error-handling.md), [general.md › Report errors only in the external interface](../coding/general.md#report-errors-only-in-the-external-interface), [python.md › Errors](../coding/python.md#errors) |
| Rendering and escaping | [Rendering belongs to the external interfaces](../philosophy.md#rendering-belongs-to-the-external-interfaces) | [general.md › The Core and Its External Interfaces](../coding/general.md#the-core-and-its-external-interfaces), [python.md › Console Output](../coding/python.md#console-output) |
| Testing | [Test behavior, not implementation](../philosophy.md#test-behavior-not-implementation) | [testing.md](../coding/testing.md) |
| Time and ambient state | [Explicit over implicit](../philosophy.md#explicit-over-implicit) | [general.md › Pass the clock, the environment and configuration in](../coding/general.md#pass-the-clock-the-environment-and-configuration-in), [encoding-and-time.md › Use UTF-8 and UTC everywhere](encoding-and-time.md#use-utf-8-and-utc-everywhere) |
| Security | [Security as a default, not a phase](../philosophy.md#security-as-a-default-not-a-phase) | [security.md › Never store a secret in cleartext](security.md#never-store-a-secret-in-cleartext-keep-it-in-the-environments-secret-store), [security.md › Keep secrets out of logs, output and history](security.md#keep-secrets-out-of-logs-output-and-history), secret scanning and push protection in [repository.md](../project-setup/repository.md#apply-the-shared-github-settings-with-iglootools); CI and publishing: [workflows.md](../project-setup/workflows.md) (least-privilege `permissions`, actions pinned by SHA), [pypi-publishing.md › Publish with trusted publishing](../project-setup/pypi-publishing.md#publish-with-trusted-publishing-never-an-api-token), [repository.md › Protect the default branch and release tags](../project-setup/repository.md#protect-the-default-branch-and-release-tags) |
| Dependencies and supply chain | [Reproducible environments](../philosophy.md#reproducible-environments) | [security.md › Supply Chain](security.md#supply-chain), [dependency-automation.md](../project-setup/dependency-automation.md), [python-tooling.md › Target the latest stable Python, unless others install the package](../project-setup/python-tooling.md#target-the-latest-stable-python-unless-others-install-the-package) |
| Observability and logging | [Observability is not optional](../philosophy.md#observability-is-not-optional), [Make everything inspectable](../philosophy.md#make-everything-inspectable) | what never goes in a log: [security.md › Keep secrets out of logs, output and history](security.md#keep-secrets-out-of-logs-output-and-history) |
| Operations: running, changing and recovering a system | [Observability is not optional](../philosophy.md#observability-is-not-optional), [Automate the toil](../philosophy.md#automate-the-toil) | runbooks as [writing.md › How-to guide](../documentation/writing.md#how-to-guide) (destructive steps marked, recovery given), settings kept as commands in [continuous-integration.md › Record repository settings as commands](../documentation/documents/continuous-integration.md#record-repository-settings-as-commands-in-one-place), recovering a release in [pypi-publishing.md › When a publish fails](../project-setup/pypi-publishing.md#when-a-publish-fails) |
| Destructive operations and dry-run | [Correctness over convenience](../philosophy.md#correctness-over-convenience) | destructive operations behind explicit opt-in: [general.md › Keep riskier changes structurally apart](../coding/general.md#keep-riskier-changes-structurally-apart); dry runs from a plan: [general.md › Decide a plan, then carry it out](../coding/general.md#decide-a-plan-then-carry-it-out), [cli.md › Offer `--dry-run`](../coding/cli.md#offer---dry-run-on-every-command-that-changes-data-or-runs-long) |
| Failure of external calls: timeouts, retries | [Assume failure in distributed systems](../philosophy.md#assume-failure-in-distributed-systems) | [resilience.md › Bound every network operation with a timeout](resilience.md#bound-every-network-operation-with-a-timeout-and-retry-only-where-the-context-calls-for-it) |
| Consistency: reading a state after changing it | [Assume failure in distributed systems](../philosophy.md#assume-failure-in-distributed-systems) | [resilience.md › Don't trust a read right after a write](resilience.md#dont-trust-a-read-right-after-a-write-unless-the-system-documents-read-your-writes-consistency) as a consumer, [resilience.md › State when a write becomes visible to reads](resilience.md#state-when-a-write-becomes-visible-to-reads-and-let-the-caller-check-that-it-has) as a provider |
| Idempotency and recovery | [Event-driven, append-only, replayable](../philosophy.md#event-driven-append-only-replayable) | [resilience.md › Make operations idempotent](resilience.md#make-operations-idempotent-and-recoverable-when-one-fails-partway) |
| External interfaces | [Task-driven interfaces, not CRUD](../philosophy.md#task-driven-interfaces-not-crud) | [general.md › The Core and Its External Interfaces](../coding/general.md#the-core-and-its-external-interfaces); for a command line, [cli.md](../coding/cli.md) |
| Architecture and boundaries | [High cohesion, low coupling](../philosophy.md#high-cohesion-low-coupling--at-every-boundary) | [general.md › Keep cohesion high and coupling low](../coding/general.md#keep-cohesion-high-and-coupling-low-at-every-level), [python.md › Module Boundaries](../coding/python.md#module-boundaries) |
| Performance | none yet | none yet |
| Configuration: format, validation, precedence | none yet | [general.md › Pass the clock, the environment and configuration in](../coding/general.md#pass-the-clock-the-environment-and-configuration-in); nothing yet on validation and precedence |

Not covered at all yet: accessibility, internationalization, privacy and
personal data, concurrency.

The audit checks some concerns that have no rule yet, under the `sec`, `perf`
and `ops` categories of [review/audit.md](../review/audit.md#categories).
Writing those rules down is the next step.
