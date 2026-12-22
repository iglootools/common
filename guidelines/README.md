# Guidelines

The shared iglootools guidelines. Start here to find which file governs a
change.

| Read | When |
|---|---|
| [applying-the-guidelines.md](applying-the-guidelines.md) | a change is about to be called done, a rule does not fit and you would depart from it, or a project's own guidelines and the shared ones disagree |
| [philosophy.md](philosophy.md) | you want the reasoning behind a rule, or are weighing an exception to one |
| [cross-cutting-concerns/](cross-cutting-concerns/README.md) | writing code that can fail, calls over a network, or handles a secret, text or a time; adding a dependency or changing how one is pinned or updated; or a change touching a concern no single file covers, such as logging |
| [coding/](coding/README.md) | writing or committing code, in any project |
| [iglootools-usage.md](iglootools-usage.md) | a task the shared `iglootools` command may already do: merging a pull request once green, releasing or adopting common, linting workflows, regenerating documentation, working across every repository of the workspace |
| [project-setup/](project-setup/README.md) | changing how a repository is configured: its build, tasks, workflows, dependencies, editor |
| [documentation/](documentation/README.md) | writing a document, or a guideline, or changing where documents live |
| [review/](review/README.md) | auditing a codebase against all of the above |

Each directory's `README.md` says which file to read for which change. Every
rule is a default, departed from as
[Documented Exceptions](applying-the-guidelines.md#documented-exceptions)
describes.
