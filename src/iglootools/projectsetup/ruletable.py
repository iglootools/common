"""
The rules `repo lint-setup` checks, with the sections they enforce.

Its table in the guidelines is generated from these rows (`mise run rule-tables`).
Each note is the table's cell as written, its links' targets `({0})`, `({1})` and
so on, the rules in their order.
"""

from iglootools.projectsetup.rules import SetupRule
from iglootools.rules import CodeRow, section

SETUP_RULE_ROWS: tuple[CodeRow, ...] = (
    CodeRow(
        (
            SetupRule.TASK_MISSING,
            SetupRule.TASK_UNREACHED,
            SetupRule.TASK_NAME,
        ),
        (
            section(
                "guidelines/project-setup/mise.md",
                "Run the checks through iglootools",
            ),
            section("guidelines/project-setup/mise.md", "Name tasks by family"),
        ),
        (
            "[Run the checks through iglootools]({0}) and [Name tasks by family]({1}): "
            "the preflights, `lint`, `fmt`, `mise-tasks` and `taskdocs` exist, "
            "`ci-preflight` where there is a `preflight.yml`, and `install` and "
            "`reinstall` in a Python project; `[tool.iglootools.tasks]` lists each own "
            "`lint-*`, `fmt-*`, `test-*` or `lock-*` task, and `ci-preflight` runs "
            "`install` and `preflight`"
        ),
    ),
    CodeRow(
        (SetupRule.MULTI_LINE_TASK,),
        (
            section(
                "guidelines/project-setup/mise.md",
                "Put a multi-line task body in a file task under `mise-tasks/`",
            ),
        ),
        "[Put a multi-line task body in a file task]({0})",
    ),
    CodeRow(
        (SetupRule.BARE_TOOL,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                (
                    "Invoke tools through `uv run --no-sync <tool>` in mise tasks, not "
                    "bare"
                ),
            ),
        ),
        "[Invoke tools through `uv run --no-sync`]({0})",
    ),
    CodeRow(
        (SetupRule.UV_INTERPRETER,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Pin uv to mise's interpreter by absolute path",
            ),
        ),
        (
            "[Pin uv to mise's interpreter by absolute path]({0}), where there is a "
            "`uv.lock`"
        ),
    ),
    CodeRow(
        (SetupRule.DEPS_UV,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Let `[deps.uv]` install the environment, and mise only source it",
            ),
            section(
                "guidelines/project-setup/python-tooling.md",
                "Create `.venv` on `mise install` with a `postinstall` hook",
            ),
        ),
        (
            "[Let `[deps.uv]` install the environment]({0}), and [create `.venv` on "
            "`mise install`]({1}), where there is a `uv.lock`"
        ),
    ),
    CodeRow(
        (SetupRule.INSTALL_TASKS,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Keep `install` and `reinstall` as tasks over `mise deps`",
            ),
        ),
        "[Keep `install` and `reinstall` as tasks over `mise deps`]({0})",
    ),
    CodeRow(
        (SetupRule.PYTEST_XDIST,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Run test suites in parallel with pytest-xdist",
            ),
        ),
        (
            "[Run test suites in parallel with pytest-xdist]({0}): pytest-xdist is a "
            "dev dependency, an own task running pytest passes `-n`, and `addopts` does"
            " not; a suite sharing one expensive resource leaves `-n` off with an "
            "ignore comment saying which"
        ),
    ),
    CodeRow(
        (SetupRule.PYTEST_OPEN_RESOURCES,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Fail the tests on a resource left open",
            ),
            section(
                "guidelines/coding/python.md",
                "Open every resource in a `with` block",
            ),
        ),
        (
            "[Fail the tests on a resource left open]({0}): pytest's `filterwarnings`"
            " makes the warnings about one errors, which holds a part of"
            " [Open every resource in a `with` block]({1})"
        ),
    ),
    CodeRow(
        (SetupRule.FORMAT_TOOLS,),
        (
            section(
                "guidelines/project-setup/formatting.md",
                "Pin dprint and rumdl in mise",
            ),
        ),
        "[Pin dprint and rumdl in mise]({0})",
    ),
    CodeRow(
        (SetupRule.VERSIONING,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Build with hatchling and uv-dynamic-versioning",
            ),
            section(
                "guidelines/project-setup/python-tooling.md",
                "Guard against a `0.0.0` release",
            ),
            section(
                "guidelines/project-setup/python-tooling.md",
                "Keep the version honest in editable installs",
            ),
        ),
        (
            "[Build with hatchling and uv-dynamic-versioning]({0}), [Guard against a "
            "`0.0.0` release]({1}) and [Keep the version honest]({2}), all reported at "
            "the `build-backend` line"
        ),
    ),
    CodeRow(
        (SetupRule.PACKAGING,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Tell hatchling what to package",
            ),
        ),
        "[Tell hatchling what to package]({0})",
    ),
    CodeRow(
        (SetupRule.GIT_ENVIRONMENT,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Run the tests apart from the repository that starts them",
            ),
        ),
        (
            "[Run the tests apart from the repository that starts them]({0}), where the"
            " code runs git"
        ),
    ),
    CodeRow(
        (SetupRule.PYTHON_VERSION,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Name the version in the three places that pin it",
            ),
        ),
        (
            "[Name the version in the three places that pin it]({0}), and ty's "
            "`python-version` where a project sets it"
        ),
    ),
    CodeRow(
        (SetupRule.BUILD_CONSTRAINTS,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Pin the build backend explicitly",
            ),
        ),
        "[Pin the build backend explicitly]({0})",
    ),
    CodeRow(
        (SetupRule.BUILD_HASHES,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Check the published build's backend against hashes",
            ),
        ),
        "[Check the published build's backend against hashes]({0})",
    ),
    CodeRow(
        (SetupRule.TY_CONFIG,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Type-check with ty, every rule an error, tests included",
            ),
            section(
                "guidelines/project-setup/ide.md",
                "Pin the venv for ty in `[tool.ty.environment]`",
            ),
        ),
        (
            "[Type-check with ty, every rule an error, tests included]({0}), [Pin the "
            "venv for ty]({1}), and no `[tool.pyright]` left"
        ),
    ),
    CodeRow(
        (
            SetupRule.PATCHING_BAN,
            SetupRule.PATCHING_FIXTURE,
        ),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Enforce the patching rule",
            ),
        ),
        (
            "[Enforce the patching rule]({0}): ruff bans the patching APIs, the root "
            "`tests/conftest.py` fails the `monkeypatch` fixture, and no other "
            "`conftest.py` defines one"
        ),
    ),
    CodeRow(
        (SetupRule.RUFF_CONFIG,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Lint and format with ruff",
            ),
        ),
        (
            "[Lint and format with ruff]({0}): `[tool.ruff.lint]` holds common's "
            "settings and ignores every rule ADR-003 lists"
        ),
    ),
    CodeRow(
        (SetupRule.BOUNDARIES_CONFIG,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Declare module boundaries as import-linter contracts",
            ),
        ),
        "[Declare module boundaries as import-linter contracts]({0})",
    ),
    CodeRow(
        (SetupRule.IGNORE_IMPORTS_REASON,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Give every `ignore_imports` entry its reason",
            ),
        ),
        "[Give every `ignore_imports` entry its reason]({0})",
    ),
    CodeRow(
        (SetupRule.GITIGNORE_ENTRY,),
        (
            section(
                "guidelines/project-setup/repository.md",
                (
                    "Ignore OS and editor cruft, and generated iglootools output, in "
                    "the committed `.gitignore`"
                ),
            ),
            section(
                "guidelines/project-setup/ide.md",
                "Never let `hverlin.mise-vscode` write `.vscode/settings.json`",
            ),
        ),
        (
            "[Ignore OS and editor cruft, and iglootools output]({0}), with "
            "[`.vscode/mise-tools/`]({1}) where `.vscode/settings.json` is committed, "
            "and `.venv/` where there is a `uv.lock`"
        ),
    ),
    CodeRow(
        (SetupRule.DPRINT_CONFIG,),
        (
            section(
                "guidelines/project-setup/formatting.md",
                "Add dprint's plugins with `dprint config add`",
            ),
            section(
                "guidelines/project-setup/formatting.md",
                "Exclude from dprint what a tool writes in its own style",
            ),
        ),
        (
            "[Add dprint's plugins]({0}) and [exclude what a tool writes in its own "
            "style]({1})"
        ),
    ),
    CodeRow(
        (SetupRule.RUMDL_CONFIG,),
        (
            section(
                "guidelines/project-setup/formatting.md",
                "Change rumdl's defaults only where they fail",
            ),
            section(
                "guidelines/project-setup/formatting.md",
                "Leave generated documents to their generator",
            ),
        ),
        (
            "[Change rumdl's defaults only where they fail]({0}), and [leave generated "
            "documents to their generator]({1})"
        ),
    ),
    CodeRow(
        (SetupRule.MISE_LOCKFILE,),
        (
            section(
                "guidelines/project-setup/mise.md",
                "Check `mise.lock` in a scratch copy",
            ),
        ),
        "[`lockfile = true` where `mise.lock` is committed]({0})",
    ),
    CodeRow(
        (SetupRule.RELEASE_AGE,),
        (
            section(
                "guidelines/project-setup/mise.md",
                "Hold mise's version resolution 14 days with `minimum_release_age`",
            ),
            section(
                "guidelines/project-setup/python-tooling.md",
                "Hold uv's resolution 14 days with `exclude-newer`",
            ),
            section(
                "guidelines/project-setup/pnpm.md",
                "Hold pnpm's resolution 14 days with `minimumReleaseAge`",
            ),
        ),
        (
            "[Hold mise's version resolution 14 days]({0}) where there is a "
            "`mise.toml`, [uv's]({1}) where there is a `uv.lock`, and [pnpm's]({2}) "
            "where `pnpm-lock.yaml` is tracked"
        ),
    ),
    CodeRow(
        (SetupRule.RELEASE_AGE_EXCEPTION,),
        (
            section(
                "guidelines/project-setup/python-tooling.md",
                "Hold uv's resolution 14 days with `exclude-newer`",
            ),
        ),
        (
            "[an `exclude-newer-package` cutoff]({0}) 14 days old or more, which the "
            "hold no longer needs"
        ),
    ),
    CodeRow(
        (SetupRule.IMAGE_DIGEST,),
        (
            section(
                "guidelines/project-setup/containers.md",
                "Pin every image by digest, with its tag in front",
            ),
        ),
        (
            "[Pin every image by digest, with its tag in front]({0}), in every "
            "Dockerfile and the dev container"
        ),
    ),
    CodeRow(
        (SetupRule.FILE_TASK,),
        (
            section(
                "guidelines/project-setup/mise.md",
                "Put a multi-line task body in a file task under `mise-tasks/`",
            ),
        ),
        "[A file task is executable, and a shell one runs bash in strict mode]({0})",
    ),
    CodeRow(
        (SetupRule.RENOVATE_TOOL,),
        (
            section(
                "guidelines/project-setup/dependency-automation.md",
                "Validate and preview the config with Renovate itself",
            ),
        ),
        (
            '[Renovate is pinned in mise with `allow_builds = ["re2"]`]({0}), where '
            "`renovate.json` is tracked"
        ),
    ),
    CodeRow(
        (SetupRule.RENOVATE_PRESET,),
        (
            section(
                "guidelines/project-setup/dependency-automation.md",
                "Extend the shared Renovate presets",
            ),
        ),
        "[Extend the shared Renovate presets]({0}), pinned to a release",
    ),
    CodeRow(
        (SetupRule.COMMUNITY_FILE,),
        (
            section(
                "guidelines/project-setup/repository.md",
                "Inherit the code of conduct and security policy from the organization",
            ),
        ),
        "[Inherit the code of conduct and security policy]({0})",
    ),
    CodeRow(
        (SetupRule.DEMO_CAST,),
        (section("guidelines/project-setup/cli-demo.md", "Keep the cast out of git"),),
        "[Keep the cast out of git]({0})",
    ),
    CodeRow(
        (SetupRule.IGLOOTOOLS_PIN,),
        (
            section(
                "guidelines/project-setup/iglootools-cli.md",
                "Install it as a dev dependency, pinned to a release",
            ),
        ),
        "[Install it as a dev dependency, pinned to a release]({0})",
    ),
    CodeRow(
        (
            SetupRule.FORMATTER_RECOMMENDED,
            SetupRule.EXTENSION_RECOMMENDED,
        ),
        (
            section(
                "guidelines/project-setup/ide.md",
                "Commit the extension set to `.vscode/extensions.json`",
            ),
        ),
        (
            "[Recommend every extension a setting names]({0}) as a formatter, and every"
            " one the project's tools need"
        ),
    ),
    CodeRow(
        (SetupRule.FORMAT_ON_SAVE,),
        (
            section(
                "guidelines/project-setup/ide.md",
                "Format on save with the tools the tasks run",
            ),
        ),
        "[Format on save with the tools the tasks run]({0})",
    ),
    CodeRow(
        (SetupRule.DEVCONTAINER_EXTENSIONS,),
        (
            section(
                "guidelines/project-setup/ide.md",
                "Install the recommended extensions in the dev container",
            ),
        ),
        "[The dev container installs exactly the recommended extensions]({0})",
    ),
    CodeRow(
        (SetupRule.MISE_WRITES_SETTINGS,),
        (
            section(
                "guidelines/project-setup/ide.md",
                "Never let `hverlin.mise-vscode` write `.vscode/settings.json`",
            ),
        ),
        "[Never let `hverlin.mise-vscode` write `.vscode/settings.json`]({0})",
    ),
    CodeRow(
        (SetupRule.TY_EXTENSION,),
        (
            section(
                "guidelines/project-setup/ide.md",
                "Recommend ty's extension, and turn Pylance off",
            ),
        ),
        "[Recommend ty's extension, and turn Pylance off]({0}), in a Python project",
    ),
    CodeRow(
        (SetupRule.DEVCONTAINER_SETTINGS,),
        (
            section(
                "guidelines/project-setup/ide.md",
                "Install the recommended extensions in the dev container",
            ),
        ),
        "[The dev container sets no VSCode settings of its own]({0})",
    ),
    CodeRow(
        (SetupRule.DEPENDABOT_UV,),
        (
            section(
                "guidelines/project-setup/dependency-automation.md",
                "Split Renovate and Dependabot by job, not by ecosystem",
            ),
        ),
        "[Every project with a `uv.lock` lists `uv` in `dependabot.yml`]({0})",
    ),
    CodeRow(
        (SetupRule.DEPENDABOT_VERSION_UPDATES,),
        (
            section(
                "guidelines/project-setup/dependency-automation.md",
                "Split Renovate and Dependabot by job, not by ecosystem",
            ),
        ),
        (
            "[Every `dependabot.yml` entry keeps version updates off with "
            "`open-pull-requests-limit: 0`]({0})"
        ),
    ),
    CodeRow(
        (SetupRule.CLAUDE_PLUGIN,),
        (
            section(
                "guidelines/project-setup/claude-code.md",
                (
                    "Install ty-lsp at project scope wherever there is Python, never at"
                    " user scope"
                ),
            ),
            section(
                "guidelines/project-setup/claude-code.md",
                "Commit `.claude/settings.json` so the team gets the plugins",
            ),
        ),
        (
            "[Install ty-lsp]({0}), and not pyright-lsp, and [commit "
            "`.claude/settings.json`]({1})"
        ),
    ),
)
