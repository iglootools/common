import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner, Result

from iglootools import cli
from iglootools.cliwiring.invocation import Invocation
from iglootools.preflight import requirements
from iglootools.project import taskblock
from iglootools.project.errors import ProjectError
from iglootools.project.settings import (
    OwnCommand,
    RetryPolicy,
    RetryWhen,
    Runtime,
    Runtimes,
    Settings,
    Suite,
    load_settings,
)
from iglootools.standards.checks import misetasks, model, ruletable, runner
from iglootools.standards.checks.model import Context, Family
from iglootools.standards.checks.registry import assemble, generators, lint, suites
from iglootools.standards.cli import running
from iglootools.standards.docs import taskdocs

PYTHON: dict[str, object] = {
    "project": {"name": "demo"},
    "build-system": {"requires": ["hatchling"]},
    "tool": {"importlinter": {}},
}
TRACKED = frozenset(
    {
        "src/demo/__init__.py",
        "tests/test_demo.py",
        "uv.lock",
        "mise.lock",
        "dprint.json",
    },
)


def _context(
    pyproject: dict[str, object] | None = None,
    tracked: frozenset[str] = TRACKED,
    scripts: frozenset[str] = frozenset(),
    settings: Settings | None = None,
) -> Context:
    return Context(
        Path("/nowhere"),
        tracked,
        dict[str, object](PYTHON if pyproject is None else pyproject),
        scripts,
        settings or Settings(),
    )


def _names(context: Context, family: Family) -> list[str]:
    return [c.name for c in assemble.available(context) if c.family == family]


def test_a_python_project_gets_the_python_checks() -> None:
    lints = _names(_context(), Family.LINT)
    for name in ("fmt-ruff", "ruff", "types", "boundaries", "dead-code", "python"):
        assert name in lints
    assert _names(_context(), Family.LOCK) == ["mise", "uv"]
    assert _names(_context(), Family.TEST) == ["pytest"]


def test_a_workspace_member_gets_the_python_checks_and_no_release() -> None:
    context = _context(
        pyproject={
            "project": {"name": "infra"},
            "tool": {"uv": {"workspace": {"members": ["tools/*"]}}, "importlinter": {}},
        },
    )
    lints = _names(context, Family.LINT)
    for name in ("fmt-ruff", "ruff", "types", "boundaries", "dead-code", "python"):
        assert name in lints
    assert "ruff" in _names(context, Family.FMT)
    assert _names(context, Family.TEST) == ["pytest"]
    assert not generators.workflow_facts(context).builds_package


def test_a_committed_build_lock_is_regenerated_and_checked() -> None:
    context = _context(tracked=TRACKED | {"build-constraints.txt"})
    assert _names(context, Family.LOCK) == ["mise", "uv", "build"]
    assert "lock-build" in _names(context, Family.LINT)


@pytest.mark.parametrize(
    ("extra", "linted"),
    [
        (frozenset(), False),
        (frozenset({".github/dependabot.yml"}), True),
        (frozenset({".github/actions/setup/action.yml"}), True),
        (frozenset({".github/workflows/preflight.yml"}), True),
    ],
)
def test_github_actions_runs_wherever_arbitre_has_a_file(
    extra: frozenset[str],
    linted: bool,  # noqa: FBT001
) -> None:
    context = _context(tracked=TRACKED | extra)
    assert ("github-actions" in _names(context, Family.LINT)) == linted


def test_fmt_sorts_python_imports_before_formatting() -> None:
    fmt = _names(_context(), Family.FMT)
    assert fmt.index("ruff-imports") < fmt.index("ruff")


def test_a_site_gets_the_package_json_scripts_and_no_python() -> None:
    context = _context(
        pyproject={"project": {"name": "site"}},
        tracked=frozenset({"pnpm-lock.yaml"}),
        scripts=frozenset({"lint", "typecheck", "test"}),
    )
    lints = _names(context, Family.LINT)
    assert "eslint" in lints
    assert "typecheck" in lints
    assert "types" not in lints
    assert "lock-pnpm" in lints
    assert _names(context, Family.TEST) == ["pnpm"]
    assert _names(context, Family.FMT) == ["eslint", "rumdl"]


def test_the_generated_workflows_are_a_generator_with_their_files() -> None:
    [workflows] = [
        c
        for c in assemble.available(_context())
        if c.family == Family.GEN and c.name == "workflows"
    ]
    assert workflows.files is not None
    assert ".github/workflows/release.yml" in workflows.files.globs
    assert "lint-workflows" in [c.task for c in assemble.available(_context())]


def test_no_workflows_generator_when_every_workflow_is_hand_written() -> None:
    settings = Settings(
        hand_written_workflows=(
            "check-links.yml",
            "renovate-mise-lock.yml",
            "uv-dependency-submission.yml",
            "release.yml",
        ),
    )
    assert "workflows" not in _names(_context(settings=settings), Family.GEN)


def test_common_lints_its_own_files_and_not_its_pins() -> None:
    common = _context(pyproject={**PYTHON, "project": {"name": "iglootools"}})
    lints = _names(common, Family.LINT)
    assert "guideline-indexes" in lints
    assert "common-pins" not in lints
    assert "common-pins" in _names(_context(), Family.LINT)


def test_dead_code_scans_what_exists() -> None:
    assert lint.dead_code_paths(_context()) == ("src", "tests")
    member = TRACKED | {"tools/iglootools-demo/iglootools_demo/cli.py"}
    assert lint.dead_code_paths(_context(tracked=member)) == (
        "src",
        "tests",
        "tools",
    )
    configured = _context(settings=Settings(dead_code_paths=("demo",)))
    assert lint.dead_code_paths(configured) == ("demo",)


def test_suites_carry_their_needs() -> None:
    settings = Settings(
        suites=(
            Suite(
                "unit",
                ("tests/",),
                ("tests/docker/",),
                "auto",
                quick=True,
                needs=(),
            ),
            Suite(
                "docker",
                ("tests/docker/",),
                (),
                "3",
                quick=False,
                needs=("docker",),
            ),
        ),
    )
    tests = [
        c
        for c in assemble.available(_context(settings=settings))
        if c.family == Family.TEST
    ]
    unit, docker = tests
    assert "--ignore=tests/docker/" in unit.argv
    assert requirements.DOCKER in docker.needs
    assert requirements.DOCKER not in unit.needs
    assert [c.name for c in runner.select(tests, Family.TEST, quick=True)] == ["unit"]


def test_an_unknown_need_is_an_error() -> None:
    settings = Settings(
        suites=(Suite("x", (), (), "auto", quick=True, needs=("gpu",)),),
    )
    with pytest.raises(suites.UnknownNeedError):
        assemble.available(_context(settings=settings))


class TestRuntimes:
    docker = Runtime("docker", ("docker",))
    machine = Runtime("machine", ())
    settings = Settings(
        suites=(
            Suite("unit", (), (), "auto", quick=True, needs=()),
            Suite("e2e", (), (), "auto", quick=False, needs=(), on_runtime=True),
        ),
        runtimes=Runtimes(docker, (docker, machine)),
    )

    def _suites(self, runtime: str | None) -> list[model.Check]:
        context = replace(_context(settings=self.settings), runtime=runtime)
        return runner.select(assemble.available(context), Family.TEST)

    @pytest.mark.parametrize(
        ("asked", "given", "needs_docker"),
        [(None, "docker", True), ("machine", "machine", False)],
    )
    def test_only_a_suite_on_a_runtime_is_told_which(
        self,
        asked: str | None,
        given: str,
        needs_docker: bool,  # noqa: FBT001
    ) -> None:
        unit, e2e = self._suites(asked)
        assert e2e.argv[-2:] == ("--test-runtime", given)
        assert (requirements.DOCKER in e2e.needs) == needs_docker
        assert "--test-runtime" not in unit.argv
        assert requirements.DOCKER not in unit.needs

    def test_an_undeclared_runtime_is_an_error_naming_the_declared(self) -> None:
        with pytest.raises(suites.UnknownRuntimeError) as raised:
            self._suites("podman")
        assert raised.value.known == ("docker", "machine")

    def test_a_project_without_runtimes_has_none_to_ask_for(self) -> None:
        with pytest.raises(suites.UnknownRuntimeError) as raised:
            assemble.available(replace(_context(), runtime="docker"))
        assert raised.value.known == ()

    def test_an_unknown_need_of_the_runtime_is_an_error(self) -> None:
        gpu = Runtime("gpu", ("gpu",))
        settings = replace(self.settings, runtimes=Runtimes(gpu, (gpu,)))
        with pytest.raises(suites.UnknownNeedError, match="runtime 'gpu'"):
            assemble.available(_context(settings=settings))


class TestRuntimeOption:
    @staticmethod
    def _run(root: Path, *args: str) -> Result:
        (root / "pyproject.toml").write_text(
            '[build-system]\nrequires = ["hatchling"]\n'
            '[tool.iglootools.test]\ndefault-runtime = "docker"\n'
            "[tool.iglootools.test.runtimes.docker]\n"
            "[tool.iglootools.test.runtimes.machine]\n"
            "[tool.iglootools.test.suites.unit]\nquick = true\n"
            "[tool.iglootools.test.suites.e2e]\non-runtime = true\n",
            encoding="utf-8",
        )
        (root / "tests").mkdir()
        (root / "tests" / "test_x.py").touch()
        for command in (["init", "-q"], ["add", "."]):
            subprocess.run(["git", *command], cwd=root, check=True)
        return CliRunner().invoke(
            cli.app,
            ["--root", str(root), "repo", "checks", *args],
            env={runner.GUARD: None},  # set when a preflight runs these tests
        )

    @pytest.mark.parametrize("command", [["preflight"], ["test"], ["test", "e2e"]])
    def test_the_named_runtime_reaches_pytest(
        self,
        tmp_path: Path,
        command: list[str],
    ) -> None:
        result = self._run(tmp_path, *command, "--test-runtime", "machine", "-n")
        assert result.exit_code == 0
        assert "-v --test-runtime machine" in result.output

    @pytest.mark.parametrize(
        ("command", "said"),
        [
            (["test", "--test-runtime", "podman"], "docker, machine"),
            (["test", "unit", "--test-runtime", "machine"], "Nothing to run"),
            (["preflight", "--quick", "--test-runtime", "machine"], "Nothing to run"),
        ],
        ids=["undeclared", "suite-on-none", "quick-suites-on-none"],
    )
    def test_a_runtime_that_would_change_nothing_is_an_error(
        self,
        tmp_path: Path,
        command: list[str],
        said: str,
    ) -> None:
        result = self._run(tmp_path, *command, "-n")
        assert result.exit_code == 2
        assert said in result.output


def _own(family: str, name: str, *argv: str) -> OwnCommand:
    return OwnCommand(family, name, argv, f"Do {name}")


class TestOwnCommands:
    def _available(self, *commands: OwnCommand) -> list[model.Check]:
        return assemble.available(_context(settings=Settings(commands=commands)))

    def test_they_join_their_family_after_the_built_in_checks(self) -> None:
        checks = self._available(
            _own("lint", "profiles", "iglootools-demo", "profiles", "check"),
            _own("preflight", "build", "pnpm", "build"),
        )
        lint, build = [c for c in checks if c.own]
        assert runner.select(checks, Family.LINT)[-1] == lint
        assert runner.select(checks, Family.LINT, ["profiles"]) == [lint]
        assert build in runner.preflight(checks, quick=False)
        assert build not in runner.preflight(checks, quick=True)

    def test_the_projects_command_line_runs_in_its_environment(self) -> None:
        checks = self._available(
            _own("lint", "profiles", "iglootools-demo", "profiles"),
            _own("preflight", "build", "pnpm", "build"),
        )
        assert [c.argv for c in checks if c.own] == [
            ("uv", "run", "--no-sync", "iglootools-demo", "profiles"),
            ("pnpm", "build"),
        ]

    def test_a_generator_is_also_the_lint_that_it_is_up_to_date(self) -> None:
        checks = self._available(_own("gen", "configdocs", "iglootools-demo", "docs"))
        gen, lint = [c for c in checks if c.own]
        assert (gen.family, lint.family) == (Family.GEN, Family.LINT)
        assert lint.argv == (*gen.argv, "--check")
        assert lint.fix == (Family.GEN, "configdocs")

    @pytest.mark.parametrize(
        "commands",
        [
            [_own("gen", "toc", "x")],
            [_own("gen", "configdocs", "x"), _own("lint", "configdocs", "x")],
            [_own("test", "slow", "x"), _own("test-quick", "slow", "x")],
        ],
        ids=["built-in", "lint-of-a-generator", "both-test-families"],
    )
    def test_a_name_that_is_taken_is_an_error(self, commands: list[OwnCommand]) -> None:
        with pytest.raises(assemble.TakenNameError):
            self._available(*commands)


class TestSelect:
    checks = assemble.available(_context())

    def test_a_group_selects_its_members(self) -> None:
        names = [c.name for c in runner.select(self.checks, Family.LINT, ["fmt"])]
        assert names == ["fmt-ruff", "fmt-dprint"]

    def test_a_task_name_selects_its_check(self) -> None:
        assert [
            c.name for c in runner.select(self.checks, Family.LINT, ["lint-types"])
        ] == [
            "types",
        ]

    def test_each_check_runs_once(self) -> None:
        chosen = runner.select(self.checks, Family.LINT, ["fmt", "fmt-ruff"])
        assert [c.name for c in chosen] == ["fmt-ruff", "fmt-dprint"]

    def test_an_unknown_name_says_what_is_known(self) -> None:
        with pytest.raises(runner.UnknownCheckError) as raised:
            runner.select(self.checks, Family.LINT, ["nope"])
        assert "types" in raised.value.known

    def test_the_requirements_are_gathered_once(self) -> None:
        needs = runner.needed(runner.preflight(self.checks, quick=False))
        assert needs == list(requirements.TASKS)

    def test_locking_needs_no_installed_environment(self) -> None:
        needs = runner.needed(runner.select(self.checks, Family.LOCK))
        assert requirements.DEPENDENCIES not in needs


def test_run_all_keeps_going_unless_told_to_stop() -> None:
    checks = runner.select(assemble.available(_context()), Family.FMT)
    assert len(runner.run_all(checks, lambda _: 1, on_start=lambda _: None)) == len(
        checks,
    )
    stopped = runner.run_all(
        checks,
        lambda _: 1,
        on_start=lambda _: None,
        fail_fast=True,
    )
    assert len(stopped) == 1


class TestMiseTasks:
    checks = assemble.available(_context())

    def test_every_check_group_and_family_has_a_task(self) -> None:
        names = [alias.name for alias in misetasks.aliases(self.checks)]
        for name in (
            "preflight",
            "preflight-quick",
            "lint",
            "lint-fmt",
            "lint-types",
            "fmt",
            "fmt-ruff",
            "gen",
            "toc",
            "lock",
            "lock-uv",
            "test",
            "test-pytest",
        ):
            assert name in names
        assert len(names) == len(set(names))

    def test_an_own_command_has_a_task_as_any_check(self) -> None:
        settings = Settings(commands=(_own("gen", "configdocs", "x"),))
        checks = assemble.available(_context(settings=settings))
        runs = {alias.name: alias.run for alias in misetasks.aliases(checks)}
        assert runs["configdocs"].endswith("iglootools repo checks gen configdocs")
        assert runs["lint-configdocs"].endswith(
            "iglootools repo checks lint configdocs",
        )

    def test_the_renovate_report_needs_a_renovate_config(self) -> None:
        tracked = TRACKED | {"renovate.json"}
        assert [a.name for a in misetasks.reports(_context(tracked=tracked))] == [
            "renovate-dry-run",
        ]
        without = _context(tracked=TRACKED - {"renovate.json"})
        assert misetasks.reports(without) == []

    def test_the_hand_written_tasks_are_replaced(self) -> None:
        document = (
            '[tools]\nuv = "1"\n\n'
            '# keep me\n[tasks.install]\nrun = "mise deps install"\n\n'
            '# the old lint\n[tasks.lint]\nrun = [{ task = "lint-ruff" }]\n\n'
            '[tasks.lint-toolchain]\nrun = "iglootools doctor --tasks"\n'
        )
        block = misetasks.render(misetasks.aliases(self.checks))
        names = [alias.name for alias in misetasks.aliases(self.checks)]
        spliced = misetasks.splice(document, block, names)
        assert "# keep me\n[tasks.install]" in spliced
        assert "the old lint" not in spliced
        assert "lint-toolchain" not in spliced
        assert "[tasks.lint-fmt]" in spliced  # generated: two formatters
        assert spliced.count("[tasks.lint]") == 1
        assert misetasks.splice(spliced, block, names) == spliced

    def test_the_block_is_replaced_in_place(self) -> None:
        block = misetasks.render([misetasks.Alias("a", "A", "run a")])
        document = f'[tools]\n\n{block}\n[tasks.own]\nrun = "x"\n'
        new = misetasks.render([misetasks.Alias("b", "B", "run b")])
        assert (
            misetasks.splice(document, new, ["b"])
            == f'[tools]\n\n{new}\n[tasks.own]\nrun = "x"\n'
        )

    def test_a_hand_written_task_the_block_gains_is_removed(self) -> None:
        old = misetasks.render([misetasks.Alias("a", "A", "run a")])
        new = misetasks.render([misetasks.Alias("b", "B", "run b")])
        document = (
            '[tasks.x]\nrun = "x"\n\n# by hand\n[tasks.b]\nrun = "b"\n\n'
            f'{old}\n[tasks.y]\nrun = "y"\n\n[tasks.c]\nrun = "c"\n'
        )
        assert (
            misetasks.splice(document, new, ["b", "c"])
            == f'[tasks.x]\nrun = "x"\n\n{new}\n[tasks.y]\nrun = "y"\n'
        )


class TestSettings:
    def test_no_pyproject_means_the_defaults(self, tmp_path: Path) -> None:
        assert load_settings(tmp_path) == Settings()

    def test_every_setting_is_read(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(
            '[tool.iglootools.docs]\ntoc-exclude = ["a/**"]\nlint-exclude = ["b/**"]\n'
            '[tool.iglootools.git]\npublished = ["content/**"]\n'
            '[tool.iglootools.test.suites.unit]\npaths = ["tests/"]\nquick = true\n'
            "[tool.iglootools.commands.lint]\n"
            'x = { run = "iglootools-demo x \\"a b\\"", description = "Check x" }\n'
            '[tool.iglootools.workflows]\nhand-written = ["check-links.yml"]\n'
            '[tool.iglootools.demo]\nscript = "demo/run.sh"\napt-packages = []\n'
            '[tool.iglootools.links]\npaths = ["./docs/**/*.md", "./README.md"]\n',
            encoding="utf-8",
        )
        settings = load_settings(tmp_path)
        assert settings.link_paths == ("./docs/**/*.md", "./README.md")
        assert settings.hand_written_workflows == ("check-links.yml",)
        assert settings.demo_script == "demo/run.sh"
        assert settings.demo_apt_packages == ()
        assert settings.toc_exclude == ("a/**",)
        assert settings.docs_lint_exclude == ("b/**",)
        assert settings.published == ("content/**",)
        assert settings.suites == (
            Suite("unit", ("tests/",), (), "auto", quick=True, needs=()),
        )
        assert settings.commands == (
            OwnCommand("lint", "x", ("iglootools-demo", "x", "a b"), "Check x"),
        )

    def test_the_test_runtimes_are_read(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(
            '[tool.iglootools.test]\ndefault-runtime = "docker-systemd"\n'
            "[tool.iglootools.test.runtimes.machine]\n"
            '[tool.iglootools.test.runtimes.docker-systemd]\nneeds = ["docker"]\n'
            "[tool.iglootools.test.suites.e2e]\non-runtime = true\n",
            encoding="utf-8",
        )
        settings = load_settings(tmp_path)
        docker = Runtime("docker-systemd", ("docker",))
        assert settings.runtimes == Runtimes(docker, (Runtime("machine", ()), docker))
        assert settings.suites is not None
        assert settings.suites[0].on_runtime

    @pytest.mark.parametrize(
        "test",
        [
            "runtimes.docker = {}",
            'runtimes.docker = {}\ndefault-runtime = "machine"',
            'default-runtime = "docker"',
            'runtimes.Docker_1 = {}\ndefault-runtime = "Docker_1"',
            "suites.e2e = { on-runtime = true }",
        ],
        ids=[
            "no-default",
            "undeclared-default",
            "default-of-none",
            "not-a-slug",
            "suite-without-runtimes",
        ],
    )
    def test_runtimes_that_do_not_fit_together_are_an_error(
        self,
        tmp_path: Path,
        test: str,
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(
            f"[tool.iglootools.test]\n{test}\n",
            encoding="utf-8",
        )
        with pytest.raises(ProjectError):
            load_settings(tmp_path)

    def test_apt_packages_left_out_mean_the_shared_default(
        self,
        tmp_path: Path,
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(
            '[tool.iglootools.demo]\nwindow-size = "80x24"\n',
            encoding="utf-8",
        )
        assert load_settings(tmp_path).demo_apt_packages is None

    def test_link_paths_left_out_mean_the_shared_default(
        self,
        tmp_path: Path,
    ) -> None:
        assert load_settings(tmp_path).link_paths is None

    @pytest.mark.parametrize(
        "paths",
        ["[]", '["./my docs/*.md"]', "[\"'./*.md'\"]", '[""]'],
        ids=["none", "a-space", "a-quote", "empty"],
    )
    def test_link_paths_the_shared_checker_cannot_take_are_an_error(
        self,
        tmp_path: Path,
        paths: str,
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(
            f"[tool.iglootools.links]\npaths = {paths}\n",
            encoding="utf-8",
        )
        with pytest.raises(ProjectError):
            load_settings(tmp_path)

    def test_a_retry_policy_is_read(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(
            "[tool.iglootools.workflows.retry]\n"
            'test-macos = { when = "no-runner" }\n'
            'check-links = { when = "failed", days = 1, max-retries = 2 }\n',
            encoding="utf-8",
        )
        assert load_settings(tmp_path).retries == (
            RetryPolicy("test-macos", RetryWhen.NO_RUNNER, days=3, max_retries=50),
            RetryPolicy("check-links", RetryWhen.FAILED, days=1, max_retries=2),
        )

    @pytest.mark.parametrize(
        ("policy", "setting"),
        [
            ("{}", "when"),
            ('{ when = "always" }', "when"),
            ('{ when = "failed" }', "max-retries"),
            ("{ max-retries = 51 }", "max-retries"),
            ("{ days = 0 }", "days"),
            ("{ days = 7 }", "days"),
            ("{ days = true }", "days"),
            ('"no-runner"', "workflows.retry.test-macos"),
        ],
    )
    def test_a_retry_policy_that_cannot_be_followed_is_an_error(
        self,
        tmp_path: Path,
        policy: str,
        setting: str,
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(
            f"[tool.iglootools.workflows]\nretry.test-macos = {policy}\n",
            encoding="utf-8",
        )
        with pytest.raises(ProjectError) as raised:
            load_settings(tmp_path)
        assert raised.value.setting == setting

    @pytest.mark.parametrize(
        ("command", "setting"),
        [
            ('build.x = { run = "x", description = "x" }', "commands.build"),
            ('lint.x = "x"', "commands.lint.x"),
            ('lint.X_1 = { run = "x", description = "x" }', "commands.lint.X_1"),
            ('lint.x = { description = "x" }', "run"),
            ('lint.x = { run = "\'x", description = "x" }', "run"),
            ('lint.x = { run = "x" }', "description"),
        ],
        ids=[
            "unknown-family",
            "not-a-table",
            "not-a-slug",
            "no-run",
            "open-quote",
            "no-description",
        ],
    )
    def test_an_own_command_that_cannot_run_is_an_error(
        self,
        tmp_path: Path,
        command: str,
        setting: str,
    ) -> None:
        (tmp_path / "pyproject.toml").write_text(
            f"[tool.iglootools.commands]\n{command}\n",
            encoding="utf-8",
        )
        with pytest.raises(ProjectError) as raised:
            load_settings(tmp_path)
        assert raised.value.setting == setting


def test_an_iglootools_check_reports_its_status(tmp_path: Path) -> None:
    ctx = typer.Context(
        typer.main.get_command(cli.app),
        obj=Invocation(root=tmp_path),
    )
    assert running.invoke(ctx, ["docs", "no-such-command"]) == 2
    assert running.invoke(ctx, ["--version"]) == 0


class TestRules:
    def _every_check(self, tmp_path: Path, *, common: bool) -> list[model.Check]:
        (tmp_path / "docs").mkdir(parents=True)
        (tmp_path / "docs/cli-reference.md").write_text("# CLI\n", encoding="utf-8")
        (tmp_path / "docs/architecture.md").write_text(
            "<!-- BEGIN MODULE OVERVIEW -->\n",
            encoding="utf-8",
        )
        (tmp_path / "docs/building-and-testing.md").write_text(
            f"{taskdocs.BEGIN_MARKER}\n",
            encoding="utf-8",
        )
        (tmp_path / "mise.toml").write_text(
            f"{taskblock.BEGIN_MARKER}\n",
            encoding="utf-8",
        )
        context = Context(
            tmp_path,
            TRACKED
            | {
                "build-constraints.txt",
                "pnpm-lock.yaml",
                "renovate.json",
                ".github/workflows/preflight.yml",
                "docs/cli-reference.md",
                "docs/architecture.md",
            },
            {**PYTHON, "project": {"name": "iglootools" if common else "demo"}},
            frozenset({"lint", "typecheck", "test"}),
            Settings(renovate_presets=("renovate/base.json",)),
        )
        return assemble.built_in(context)

    @pytest.mark.parametrize("common", [True, False], ids=["common", "project"])
    def test_every_built_in_check_names_the_rules_it_enforces(
        self,
        tmp_path: Path,
        common: bool,  # noqa: FBT001
    ) -> None:
        checks = self._every_check(tmp_path, common=common)
        unnamed = [
            check.task
            for check in checks
            if not check.rules
            and ruletable.CHECK_RULES.get((check.family, check.name)) != ()
        ]
        assert unnamed == []

    def test_every_entry_of_the_table_is_a_check(self, tmp_path: Path) -> None:
        names = {
            (check.family, check.name)
            for common in (True, False)
            for check in self._every_check(tmp_path / str(common), common=common)
        }
        assert set(ruletable.CHECK_RULES) - names == set()

    def test_a_project_without_mise_tasks_is_not_asked_for_them(self) -> None:
        names = _names(_context(), Family.GEN) + _names(_context(), Family.LINT)
        assert {"mise-tasks", "taskdocs"} & set(names) == set()

    def test_an_own_command_names_no_rule(self) -> None:
        settings = Settings(commands=(_own("lint", "configdocs", "x"),))
        own = assemble.own(_context(settings=settings))
        assert [check.rules for check in own] == [()]
