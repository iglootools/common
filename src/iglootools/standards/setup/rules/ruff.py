"""ruff's settings, and the APIs it bans (python-tooling.md)."""

from collections.abc import Mapping, Sequence
from typing import cast

from iglootools.standards.setup.findings import SetupFinding, SetupRule
from iglootools.standards.setup.fixes import AddItem, Fix, SetValue
from iglootools.standards.setup.lookup import pyproject_line
from iglootools.standards.setup.model import PYPROJECT, Project, table
from iglootools.standards.setup.rules.values import strings

PATCHING_APIS = ("unittest.mock", "pytest.MonkeyPatch")
"""The APIs ruff bans once the monkeypatch fixture is gone (python-tooling.md)."""


PATCHING_ADVICE = (
    "Inject a fake through a parameter instead of patching (testing.md, Patch only in"
    " the three documented cases)."
)
"""What ruff says where one of PATCHING_APIS is used."""


RUFF_LINT = ("tool", "ruff", "lint")


def check_patching_ban(project: Project) -> list[SetupFinding]:
    """Check that ruff bans the APIs that patch (python-tooling.md)."""
    banned = table(project.pyproject, "tool", "ruff", "lint", "flake8-tidy-imports")
    apis = cast("Mapping[str, object]", banned.get("banned-api", {}))
    return [
        SetupFinding(
            PYPROJECT,
            1,
            SetupRule.PATCHING_BAN,
            api,
            fix=SetValue(
                (*RUFF_LINT, "flake8-tidy-imports", "banned-api", api),
                {"msg": PATCHING_ADVICE},
            ),
        )
        for api in PATCHING_APIS
        if api not in apis
    ]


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


def check_ruff(project: Project) -> list[SetupFinding]:
    """
    Check that `[tool.ruff.lint]` selects every rule but ADR-003's, as common does.

    A project may ignore more, for an exception of its own.
    """
    lint = table(project.pyproject, "tool", "ruff", "lint")
    ignored = set(strings(lint.get("ignore")))
    extended = set(strings(lint.get("extend-select")))
    pattern, rule = REFACTORING_IGNORE
    per_file = strings(table(lint, "per-file-ignores").get(pattern))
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
