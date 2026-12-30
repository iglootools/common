"""
The rules about each tool's own configuration, beyond the tasks that run it.

ruff, pytest and import-linter in `pyproject.toml` and the patching fixture in a
`conftest.py` (python-tooling.md); `dprint.json` and `.rumdl.toml` (formatting.md);
mise's lockfile setting and its file tasks (mise.md); and the Renovate that validates
`renovate.json` (dependency-automation.md). Each is a setting nothing fails on when it
is wrong: the tool runs, and checks less than the project thinks.
"""

import re
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import cast

from iglootools.projectsetup.fixes import (
    AddAfterHeader,
    AddItem,
    Fix,
    MakeExecutable,
    RemoveItem,
    SetShebang,
    SetValue,
    SetYamlKey,
)
from iglootools.projectsetup.model import (
    DEVCONTAINER,
    DPRINT,
    EXECUTABLE_MODE,
    MISE_TASKS,
    MISE_TOML,
    PNPM_WORKSPACE,
    PYPROJECT,
    RENOVATE,
    RUMDL,
    Project,
    SetupFinding,
    SetupRule,
    pyproject_line,
    table,
)
from iglootools.projectsetup.rules import RUFF_LINT

ADR_003_IGNORES = frozenset(
    {
        "D203",
        "D212",
        "CPY001",
        "TC001",
        "TC002",
        "TC003",
        "RET505",
        "RET506",
        "RET507",
        "RET508",
        "C901",
        "PLR0911",
        "PLR0912",
        "PLR0913",
        "S603",
        "S607",
    },
)
"""The ruff rules every project ignores, each for the reason ADR-003 gives."""

RUFF_SETTINGS: tuple[tuple[tuple[str, ...], object], ...] = (
    (("select",), ["ALL"]),
    (("preview",), True),
    (("explicit-preview-rules",), True),
    (("flake8-tidy-imports", "ban-relative-imports"), "all"),
    (("pylint", "max-statements"), 30),
    (("isort", "combine-as-imports"), True),
)
"""The settings of `[tool.ruff.lint]` every project shares, by their keys under it."""

RUFF_PREVIEW_RULES = ("PLW1514",)
"""The preview rules `extend-select` turns on, which `select = ["ALL"]` leaves out."""

REFACTORING_IGNORE = ("tmp-refactoring/**", "INP001")
"""A refactoring's script is a standalone file, not a module of a package (git.md)."""

_MONKEYPATCH = re.compile(r"^\s*def monkeypatch\(", re.MULTILINE)
_FAILS = re.compile(r"\bfail\(")
_XDIST_OPTION = re.compile(r"^(?:-n(?:\d+|auto|logical)?|--numprocesses.*|-n=.*)$")

DPRINT_PLUGINS = ("json", "toml", "yaml", "dockerfile")
"""What dprint formats: every format with no formatter of its own (formatting.md)."""
DPRINT_FOREIGN_PLUGINS = ("markdown", "ruff")
"""The formats another tool owns: rumdl formats Markdown, and ruff Python."""
DPRINT_OWN_STYLE = (".mise/locks/", "pnpm-lock.yaml", "package-lock.json")
"""What another tool rewrites in its own style, which dprint must leave alone."""

RUMDL_MD013 = (("reflow", True), ("code-blocks", False), ("headings", False))
"""The settings of rumdl's MD013 every project changes, and their values."""
FRONT_MATTER_MARKDOWN = (
    "skills/**/SKILL.md",
    "agents/*.md",
    ".claude/skills/**/SKILL.md",
    ".claude/agents/*.md",
)
"""Claude Code's skills and agents, which open with front matter and no heading."""
CLI_REFERENCE = "docs/cli-reference.md"
"""Where `iglootools docs cli` writes the CLI reference, unless configured."""

BASH_SHEBANG = "#!/usr/bin/env bash"
_SHELL_SHEBANG = re.compile(r"^#!.*\b(?:ba)?sh\b")
STRICT_MODE = "set -euo pipefail"
_STRICT_MODE = re.compile(r"^\s*set\s+-(?=\w*e)(?=\w*u)\w*o\s+pipefail\b", re.MULTILINE)

RELEASE_AGE = timedelta(days=14)
"""The hold on new releases (security.md)."""
RELEASE_AGE_MISE = "14d"
RELEASE_AGE_UV = "14 days"
RELEASE_AGE_PNPM = "20160"
"""The hold, in each tool's spelling: pnpm counts it in minutes."""
_PNPM_RELEASE_AGE = re.compile(r"^minimumReleaseAge:\s*(?P<value>[^#\s]+)")
OPEN_RESOURCE_FILTERS = (
    "error::ResourceWarning",
    "error::pytest.PytestUnraisableExceptionWarning",
)
"""
The `filterwarnings` that fail a test leaving a file or a socket open.

Python warns while it discards the object, where nothing can catch an exception, so
pytest turns the first error into the second warning.
"""

RENOVATE_TOOL = "npm:renovate"
RENOVATE_BUILDS = "re2"


def check_tool_config(project: Project) -> list[SetupFinding]:
    """Check how each tool is configured, where the project uses it."""
    return [
        *(
            [
                *check_ruff(project),
                *check_pytest_addopts(project),
                *check_open_resources(project),
                *check_patching_fixture(project),
                *check_boundaries(project),
            ]
            if project.is_python
            else []
        ),
        *check_dprint(project),
        *check_rumdl(project),
        *check_mise_lockfile(project),
        *check_release_age(project),
        *check_image_digests(project),
        *check_file_tasks(project),
        *check_renovate_tool(project),
    ]


# python-tooling.md


def check_ruff(project: Project) -> list[SetupFinding]:
    """
    Check that `[tool.ruff.lint]` selects every rule but ADR-003's, as common does.

    A project may ignore more, for an exception of its own.
    """
    lint = table(project.pyproject, "tool", "ruff", "lint")
    ignored = set(_strings(lint.get("ignore")))
    extended = set(_strings(lint.get("extend-select")))
    pattern, rule = REFACTORING_IGNORE
    per_file = _strings(table(lint, "per-file-ignores").get(pattern))
    return [
        *(
            _ruff_finding(
                project,
                ".".join(keys),
                repr(_toml_value(value)),
                SetValue((*RUFF_LINT, *keys), value),
            )
            for keys, value in RUFF_SETTINGS
            if _get(lint, keys) != value
        ),
        *(
            _ruff_finding(
                project,
                "ignore",
                code,
                AddItem((*RUFF_LINT, "ignore"), code),
            )
            for code in sorted(ADR_003_IGNORES - ignored)
        ),
        *(
            _ruff_finding(
                project,
                "extend-select",
                code,
                AddItem((*RUFF_LINT, "extend-select"), code),
            )
            for code in RUFF_PREVIEW_RULES
            if code not in extended
        ),
        *(
            [
                _ruff_finding(
                    project,
                    f"per-file-ignores.{pattern!r}",
                    rule,
                    AddItem((*RUFF_LINT, "per-file-ignores", pattern), rule),
                ),
            ]
            if rule not in per_file
            else []
        ),
    ]


def _ruff_finding(project: Project, key: str, expected: str, fix: Fix) -> SetupFinding:
    line = pyproject_line(project, key.rsplit(".", maxsplit=1)[-1].strip("'"))
    return SetupFinding(
        PYPROJECT,
        line,
        SetupRule.RUFF_CONFIG,
        key,
        expected=expected,
        fix=fix,
    )


def _toml_value(value: object) -> object:
    """Return *value* as TOML writes it, for a message: `true`, not `True`."""
    return str(value).lower() if isinstance(value, bool) else value


def _get(data: Mapping[str, object], keys: Sequence[str]) -> object:
    current: object = data
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = cast("Mapping[str, object]", current).get(key)
    return current


def check_open_resources(project: Project) -> list[SetupFinding]:
    """Check that pytest fails a test that leaves a resource open."""
    if "tests" not in project.directories:
        return []
    native = table(project.pyproject, "tool", "pytest")
    ini = table(native, "ini_options")
    # pytest refuses a project that configures it in both tables.
    is_native = not ini and bool(native)
    configured, prefix = (
        (native, ("tool", "pytest"))
        if is_native
        else (ini, ("tool", "pytest", "ini_options"))
    )
    filters = _strings(configured.get("filterwarnings"))
    return [
        SetupFinding(
            PYPROJECT,
            pyproject_line(project, "filterwarnings"),
            SetupRule.PYTEST_OPEN_RESOURCES,
            "filterwarnings",
            expected=wanted,
            fix=AddItem((*prefix, "filterwarnings"), wanted),
        )
        for wanted in OPEN_RESOURCE_FILTERS
        if wanted not in filters
    ]


def check_pytest_addopts(project: Project) -> list[SetupFinding]:
    """Check that `addopts` leaves `-n` to the suites (Run test suites in parallel)."""
    found = [
        options
        for options in (
            table(project.pyproject, "tool", "pytest", "ini_options").get("addopts"),
            table(project.pyproject, "tool", "pytest").get("addopts"),
        )
        if options is not None
    ]
    words = [
        word
        for options in found
        for word in (options.split() if isinstance(options, str) else _strings(options))
    ]
    return (
        [
            SetupFinding(
                PYPROJECT,
                pyproject_line(project, "addopts"),
                SetupRule.PYTEST_XDIST,
                "addopts",
                expected="no -n",
            ),
        ]
        if any(_XDIST_OPTION.match(word) for word in words)
        else []
    )


def check_patching_fixture(project: Project) -> list[SetupFinding]:
    """
    Check that the root `conftest.py` fails the monkeypatch fixture, and no other one.

    A `monkeypatch` fixture in any other `conftest.py` would re-enable patching for
    its whole directory (python-tooling.md › Enforce the patching rule).
    """
    if "tests" not in project.directories:
        return []
    root = project.conftest or ""
    disabled = _MONKEYPATCH.search(root) is not None and _FAILS.search(root) is not None
    return [
        *(
            []
            if disabled
            else [
                SetupFinding(
                    Path("tests/conftest.py"),
                    1,
                    SetupRule.PATCHING_FIXTURE,
                    "tests/conftest.py",
                    expected="a monkeypatch fixture calling pytest.fail",
                ),
            ]
        ),
        *(
            SetupFinding(
                Path(path),
                _line_of(text, _MONKEYPATCH),
                SetupRule.PATCHING_FIXTURE,
                path,
            )
            for path, text in project.conftests.items()
            if path != "tests/conftest.py" and _MONKEYPATCH.search(text)
        ),
    ]


def _line_of(text: str, pattern: re.Pattern[str]) -> int:
    match = pattern.search(text)
    return text.count("\n", 0, match.start()) + 1 if match else 1


def check_boundaries(project: Project) -> list[SetupFinding]:
    """
    Check that import-linter is configured, so the boundaries check runs at all.

    `lint-boundaries` runs only where `[tool.importlinter]` names a root package with
    a contract, so a project without one checks no boundary and says nothing.
    """
    linter = table(project.pyproject, "tool", "importlinter")
    contracts = linter.get("contracts")
    wanted = (
        ("root_package", "root_package" in linter or "root_packages" in linter),
        ("include_external_packages", linter.get("include_external_packages") is True),
        (
            "contracts",
            isinstance(contracts, list) and bool(cast("list[object]", contracts)),
        ),
    )
    return [
        SetupFinding(
            PYPROJECT,
            pyproject_line(project, key),
            SetupRule.BOUNDARIES_CONFIG,
            key,
            fix=SetValue(("tool", "importlinter", key), value=True)
            if key == "include_external_packages" and linter
            else None,
        )
        for key, present in wanted
        if not present
    ]


# formatting.md


def check_dprint(project: Project) -> list[SetupFinding]:
    """
    Check that dprint formats what nothing else does, and leaves the rest alone.

    Its plugins cover JSON, TOML, YAML and Dockerfiles, and none Markdown or Python;
    its `excludes` name the files another tool rewrites in its own style.
    """
    if project.dprint is None:
        return []
    config = _mapping(project.dprint)
    plugins = [name.lower() for name in _strings(config.get("plugins"))]
    excludes = {_pattern(entry) for entry in _strings(config.get("excludes"))}
    lines = project.dprint_lines
    return [
        *(
            SetupFinding(
                DPRINT,
                _line(lines, '"plugins"'),
                SetupRule.DPRINT_CONFIG,
                f"no {kind} plugin",
                expected="dprint config add",
            )
            for kind in DPRINT_PLUGINS
            if not any(kind in plugin for plugin in plugins)
        ),
        *(
            SetupFinding(
                DPRINT,
                _line(lines, plugin),
                SetupRule.DPRINT_CONFIG,
                plugin,
                fix=RemoveItem(("plugins",), plugin),
            )
            for plugin in _strings(config.get("plugins"))
            if any(kind in plugin.lower() for kind in DPRINT_FOREIGN_PLUGINS)
        ),
        *(
            SetupFinding(
                DPRINT,
                _line(lines, '"excludes"'),
                SetupRule.DPRINT_CONFIG,
                f"{path} is not excluded",
                fix=AddItem(("excludes",), path),
            )
            for path in DPRINT_OWN_STYLE
            if _is_tracked(project, path) and _pattern(path) not in excludes
        ),
    ]


def _pattern(entry: str) -> str:
    """Return a path pattern without what spells the same files differently."""
    return entry.removeprefix("./").removesuffix("/**").strip("/")


def _is_tracked(project: Project, path: str) -> bool:
    """Whether git tracks *path*, or a file under it when it ends with `/`."""
    if path.endswith("/"):
        return any(name.startswith(path) for name in project.tracked)
    return path in project.tracked


def check_rumdl(project: Project) -> list[SetupFinding]:
    """
    Check rumdl's three changed defaults, and what it must leave alone.

    Skills and agents open with front matter, not a heading (MD041); the generated CLI
    reference is its generator's to format.
    """
    if project.rumdl is None:
        return []
    md013 = table(project.rumdl, "MD013")
    lines = project.rumdl_lines
    return [
        *(
            SetupFinding(
                RUMDL,
                _line(lines, key),
                SetupRule.RUMDL_CONFIG,
                f"MD013 {key}",
                expected=str(value).lower(),
                fix=SetValue(("MD013", _spelling(md013, key)), value),
            )
            for key, value in RUMDL_MD013
            if md013.get(key, md013.get(key.replace("-", "_"))) is not value
        ),
        *(
            SetupFinding(
                RUMDL,
                _line(lines, "[per-file-ignores]"),
                SetupRule.RUMDL_CONFIG,
                f"{path} is not exempt from MD041",
                fix=AddItem(
                    (
                        "per-file-ignores",
                        next(p for p in FRONT_MATTER_MARKDOWN if _matches(path, [p])),
                    ),
                    "MD041",
                ),
            )
            for path in sorted(project.tracked)
            if _matches(path, FRONT_MATTER_MARKDOWN)
            and not _ignores_md041(project.rumdl, path)
        ),
        *(
            SetupFinding(
                RUMDL,
                _line(lines, "exclude"),
                SetupRule.RUMDL_CONFIG,
                f"{reference} is not excluded",
                fix=AddItem(("global", "exclude"), reference),
            )
            for reference in [_cli_reference(project)]
            if reference in project.tracked
            and not _matches(
                reference,
                [*_strings(table(project.rumdl, "global").get("exclude"))],
            )
        ),
    ]


def _spelling(settings: Mapping[str, object], key: str) -> str:
    """Return how *settings* spells *key*, which rumdl reads with `-` or `_`."""
    underscored = key.replace("-", "_")
    return underscored if underscored in settings else key


def _cli_reference(project: Project) -> str:
    configured = table(project.pyproject, "tool", "iglootools", "docs").get(
        "cli-reference",
    )
    return configured if isinstance(configured, str) else CLI_REFERENCE


def _matches(path: str, patterns: Sequence[str]) -> bool:
    """Whether *path* is one of *patterns*, a file a glob matches, or under a dir."""
    pure = PurePosixPath(path)
    return any(
        path == pattern.strip("/")
        or path.startswith(pattern.rstrip("/") + "/")
        or pure.full_match(pattern)
        for pattern in patterns
    )


def _ignores_md041(rumdl: Mapping[str, object], path: str) -> bool:
    ignores = table(rumdl, "per-file-ignores")
    return any(
        "MD041" in _strings(rules) and _matches(path, [pattern])
        for pattern, rules in ignores.items()
    )


# mise.md


def check_mise_lockfile(project: Project) -> list[SetupFinding]:
    """Check that a project committing `mise.lock` has mise record every tool in it."""
    if "mise.lock" not in project.tracked:
        return []
    lockfile = table(project.mise, "settings").get("lockfile")
    return (
        []
        if lockfile is True
        else [
            SetupFinding(
                MISE_TOML,
                _line(project.mise_lines, "[settings]"),
                SetupRule.MISE_LOCKFILE,
                "settings.lockfile",
                expected="true",
                fix=SetValue(("settings", "lockfile"), value=True),
            ),
        ]
    )


def check_release_age(project: Project) -> list[SetupFinding]:
    """
    Check that mise, uv and pnpm resolve no release younger than the hold.

    mise's `minimum_release_age` where the project has a `mise.toml`, uv's
    `exclude-newer` where it has a `uv.lock`, pnpm's `minimumReleaseAge` where it
    tracks a `pnpm-lock.yaml`: Renovate holds its own updates, and these hold the
    ones a person makes with `mise use`, `uv add` or `pnpm add`, and the
    transitive packages a lock refresh pulls in.
    """
    mise = table(project.mise, "settings").get("minimum_release_age")
    uv = table(project.pyproject, "tool", "uv").get("exclude-newer")
    pnpm = next(
        (
            (number, match["value"])
            for number, line in enumerate(project.pnpm_workspace_lines, start=1)
            if (match := _PNPM_RELEASE_AGE.match(line))
        ),
        (1, None),
    )
    return [
        *(
            [
                SetupFinding(
                    MISE_TOML,
                    _line(project.mise_lines, "[settings]"),
                    SetupRule.RELEASE_AGE,
                    "settings.minimum_release_age",
                    expected=RELEASE_AGE_MISE,
                    fix=SetValue(
                        ("settings", "minimum_release_age"),
                        RELEASE_AGE_MISE,
                    ),
                ),
            ]
            if project.mise and mise != RELEASE_AGE_MISE
            else []
        ),
        *(
            [
                SetupFinding(
                    PYPROJECT,
                    _line(project.pyproject_lines, "[tool.uv]"),
                    SetupRule.RELEASE_AGE,
                    "tool.uv.exclude-newer",
                    expected=RELEASE_AGE_UV,
                    fix=SetValue(("tool", "uv", "exclude-newer"), RELEASE_AGE_UV),
                ),
            ]
            if project.has_uv_lock and uv != RELEASE_AGE_UV
            else []
        ),
        *(
            [
                SetupFinding(
                    PNPM_WORKSPACE,
                    pnpm[0],
                    SetupRule.RELEASE_AGE,
                    "minimumReleaseAge",
                    expected=RELEASE_AGE_PNPM,
                    fix=SetYamlKey("minimumReleaseAge", RELEASE_AGE_PNPM),
                ),
            ]
            if "pnpm-lock.yaml" in project.tracked and pnpm[1] != RELEASE_AGE_PNPM
            else []
        ),
        *check_release_age_exceptions(project),
    ]


def check_release_age_exceptions(project: Project) -> list[SetupFinding]:
    """
    Check that no `exclude-newer-package` cutoff has outlived the hold.

    A cutoff takes one release early; 14 days after it, the hold lets that release
    through anyway, and the entry only keeps the package's later releases unheld.
    A cutoff that is not a time, such as `false`, is left to review.
    """
    if project.today is None:
        return []
    cutoffs = table(project.pyproject, "tool", "uv").get("exclude-newer-package")
    return (
        [
            SetupFinding(
                PYPROJECT,
                _line(project.pyproject_lines, "exclude-newer-package"),
                SetupRule.RELEASE_AGE_EXCEPTION,
                f"tool.uv.exclude-newer-package.{package}",
                expected=str(cutoff),
            )
            for package, cutoff in cast("Mapping[str, object]", cutoffs).items()
            if (day := _cutoff_day(cutoff)) is not None
            and day + RELEASE_AGE <= project.today
        ]
        if isinstance(cutoffs, Mapping)
        else []
    )


def _cutoff_day(cutoff: object) -> date | None:
    """Return the UTC day of an RFC 3339 cutoff, or None for anything else."""
    if not isinstance(cutoff, str):
        return None
    try:
        return datetime.fromisoformat(cutoff).astimezone(UTC).date()
    except ValueError:
        return None


# containers.md

_FROM = re.compile(
    r"^\s*FROM\s+(?:--platform=\S+\s+)?(?P<image>\S+)(?:\s+AS\s+(?P<stage>\S+))?",
    re.IGNORECASE,
)
_COPY_FROM = re.compile(r"^\s*COPY\s+(?:.*\s)?--from=(?P<image>\S+)", re.IGNORECASE)
_DIGEST = "@sha256:"


def check_image_digests(project: Project) -> list[SetupFinding]:
    """
    Check that every image a Dockerfile or the dev container names is pinned by digest.

    A Dockerfile's `FROM` and `COPY --from=` name an image, except `scratch`, an
    earlier stage, and a name built from an `ARG`, which only the build resolves.
    """
    return [
        *(
            finding
            for path, text in project.dockerfiles.items()
            for finding in _dockerfile_digests(Path(path), text)
        ),
        *_devcontainer_digest(project),
    ]


def _dockerfile_digests(path: Path, text: str) -> list[SetupFinding]:
    named = [
        (number, match.group("image"), match.groupdict().get("stage"))
        for number, line in enumerate(text.splitlines(), start=1)
        if (match := _FROM.match(line) or _COPY_FROM.match(line)) is not None
    ]
    return [
        SetupFinding(path, number, SetupRule.IMAGE_DIGEST, image)
        for index, (number, image, _) in enumerate(named)
        if _is_unpinned_image(
            image,
            {stage.lower() for _, _, stage in named[:index] if stage is not None},
        )
    ]


def _is_unpinned_image(image: str, stages: set[str]) -> bool:
    return not (
        _DIGEST in image
        or image.lower() == "scratch"
        or image.lower() in stages
        or image.isdigit()
        or "$" in image
    )


def _devcontainer_digest(project: Project) -> list[SetupFinding]:
    image = _mapping(project.devcontainer).get("image")
    return (
        [
            SetupFinding(
                DEVCONTAINER,
                _line(project.devcontainer_lines, '"image"'),
                SetupRule.IMAGE_DIGEST,
                image,
            ),
        ]
        if isinstance(image, str) and _DIGEST not in image and "$" not in image
        else []
    )


def check_file_tasks(project: Project) -> list[SetupFinding]:
    """
    Check that each file task is executable, and a shell one runs strict bash.

    mise silently ignores a file task that is not executable: the task vanishes.
    """
    prefix = f"{MISE_TASKS.as_posix()}/"
    return [
        finding
        for path in sorted(project.tracked)
        if path.startswith(prefix)
        for finding in (
            *_mode_findings(project, path),
            *_shell_findings(
                path,
                project.file_tasks.get(path.removeprefix(prefix).replace("/", ":"), ""),
            ),
        )
    ]


def _mode_findings(project: Project, path: str) -> list[SetupFinding]:
    return (
        []
        if path in project.executables
        else [
            SetupFinding(
                Path(path),
                1,
                SetupRule.FILE_TASK,
                "mode",
                expected=EXECUTABLE_MODE,
                fix=MakeExecutable(),
            ),
        ]
    )


def _shell_findings(path: str, text: str) -> list[SetupFinding]:
    first = text.splitlines()[0] if text else ""
    if not _SHELL_SHEBANG.match(first):
        return []
    return [
        *(
            [
                SetupFinding(
                    Path(path),
                    1,
                    SetupRule.FILE_TASK,
                    first,
                    expected=BASH_SHEBANG,
                    fix=SetShebang(BASH_SHEBANG),
                ),
            ]
            if first.strip() != BASH_SHEBANG
            else []
        ),
        *(
            []
            if _STRICT_MODE.search(text)
            else [
                SetupFinding(
                    Path(path),
                    1,
                    SetupRule.FILE_TASK,
                    "no strict mode",
                    expected=STRICT_MODE,
                    fix=AddAfterHeader(STRICT_MODE),
                ),
            ]
        ),
    ]


# dependency-automation.md


def check_renovate_tool(project: Project) -> list[SetupFinding]:
    """Check that Renovate is pinned in mise with re2, where `renovate.json` is."""
    if RENOVATE.as_posix() not in project.tracked:
        return []
    pin = table(project.mise, "tools").get(RENOVATE_TOOL)
    pinned = ("tools", RENOVATE_TOOL)
    fix = (
        SetValue(pinned, {"version": pin, "allow_builds": [RENOVATE_BUILDS]})
        if isinstance(pin, str)
        else AddItem((*pinned, "allow_builds"), RENOVATE_BUILDS)
        if isinstance(pin, dict)
        else None
    )
    builds = _strings(_mapping(pin).get("allow_builds"))
    return (
        []
        if RENOVATE_BUILDS in builds
        else [
            SetupFinding(
                MISE_TOML,
                _line(project.mise_lines, f'"{RENOVATE_TOOL}"'),
                SetupRule.RENOVATE_TOOL,
                RENOVATE_TOOL,
                expected=f'allow_builds = ["{RENOVATE_BUILDS}"]',
                fix=fix,
            ),
        ]
    )


def _mapping(value: object) -> Mapping[str, object]:
    return cast("Mapping[str, object]", value) if isinstance(value, dict) else {}


def _strings(value: object) -> list[str]:
    items = cast("list[object]", value) if isinstance(value, list) else []
    return [item for item in items if isinstance(item, str)]


def _line(lines: Sequence[str], text: str) -> int:
    """Return the first line (1-based) holding *text*, or 1."""
    return next(
        (number for number, line in enumerate(lines, start=1) if text in line),
        1,
    )
