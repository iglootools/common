# README

What a project's `README.md` holds, and what it leaves to other documents. Read
it before writing the README or adding a section to it. Where the README sits
among the other documents is in
[layout.md](../layout.md#split-readmemd-contributingmd-and-docs-by-reader); it
is an [index](../writing.md#index) that also makes the case for the project.

## Make the README a pitch that links out

The README is for someone deciding whether to use the project. It holds what the
project does, badges, a demo, the main use cases, non-goals and known
limitations, its philosophy, related projects, links to the user documentation
and to the
[documents for both readers](../layout.md#write-the-documents-the-projects-shape-calls-for-one-name-per-role),
a link to `CONTRIBUTING.md`, and the license.

**Why:** every prospective user reads it, on GitHub and on PyPI, and decides
from it. Anything longer than a section belongs in a document they can choose to
open.

**Not checked:** it takes judgement: what a prospective user needs before
deciding is a reading of the README.

- **Installation, usage and the feature list get one sentence and a link.**
  There is no "Development" section: that is `CONTRIBUTING.md`.
- **State non-goals and known limitations.** A prospective user needs them
  before installing, not after.
- **A CLI project embeds its demo near the top**, as
  [cli-demo.md](../../project-setup/cli-demo.md#embed-the-cast-at-the-top-of-the-readme)
  describes.
- **Use absolute GitHub URLs when the README is also the package's long
  description** (`readme = "README.md"`), such as
  `https://github.com/iglootools/<repo>/blob/main/docs/usage.md`. PyPI renders
  it without the repository, so relative links break there.
