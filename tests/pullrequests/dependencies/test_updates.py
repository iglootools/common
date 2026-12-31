from textwrap import dedent

from iglootools.pullrequests.dependencies.updates import Update, parse_updates

RENOVATE = dedent(
    """\
    This PR contains the following updates:

    | Package | Type | Update | Change | Pending | [Age](https://docs.renovatebot.com/merge-confidence/) |
    |---|---|---|---|---|---|
    | [jdx/mise](https://redirect.github.com/jdx/mise) |  | patch | `2026.12.4` → `2026.12.5` | `2026.12.15` (+9) | ![age](https://developer.mend.io/a) |
    | [jdx/mise](https://redirect.github.com/jdx/mise) | uses-with | patch | `2026.12.4` → `2026.12.5` | `v2026.12.15` (+9) | ![age](https://developer.mend.io/b) |
    | [npm:renovate](https://renovatebot.com) ([source](https://redirect.github.com/renovatebot/renovate)) | tools | minor | [`45.17.1` → `45.20.3`](https://octochangelog.com/compare) | `45.47.4` (+104) | ![age](https://developer.mend.io/c) |

    ---

    ### Release Notes

    | Not | The | Table |
    |---|---|---|
    | Package | Change | `1` → `2` |
    """,  # noqa: E501 - Renovate writes each row on one line
)

RENOVATE_REPLACEMENT = dedent(
    """\
    This PR contains the following updates:

    | Package | Type | Update | Change |
    |---|---|---|---|
    | [jactionlint](https://redirect.github.com/jdx/jactionlint) → [arbitre](https://redirect.github.com/jdx/jactionlint) | tools | replacement | `2.7.1` → `3.0.0` |

    This is a special PR that replaces `jactionlint`.
    """,  # noqa: E501 - Renovate writes each row on one line
)

DEPENDABOT = dedent(
    """\
    Bumps [cross-spawn](https://github.com/x/cross-spawn) from 7.0.6 to 7.1.2.
    <details>
    <summary>Release notes</summary>
    Bumps [other](https://example.com) from 1.0.0 to 2.0.0.
    </details>
    """,
)

DEPENDABOT_GROUP = dedent(
    """\
    Bumps the uv group with 2 updates in the / directory: [certifi](https://github.com/certifi/python-certifi) and [pillow](https://github.com/python-pillow/Pillow).

    Updates `certifi` from 2026.7.22 to 2026.10.19
    <details>
    <summary>Commits</summary>
    <li>Bump actions/download-artifact from 8.0.1 to 8.0.2</li>
    </details>

    Updates `pillow` from 12.0.0 to 12.1.0
    """,  # noqa: E501 - Dependabot writes the sentence on one line
)


class TestParseUpdates:
    def test_renovate_s_table_is_read_by_column_name_each_update_once(self) -> None:
        assert parse_updates(RENOVATE) == (
            Update("jdx/mise", "2026.12.4", "2026.12.5", "patch"),
            Update("npm:renovate", "45.17.1", "45.20.3", "minor"),
        )

    def test_a_replacement_names_both_packages(self) -> None:
        assert parse_updates(RENOVATE_REPLACEMENT) == (
            Update("jactionlint → arbitre", "2.7.1", "3.0.0", "replacement"),
        )

    def test_a_row_whose_change_has_no_arrow_is_left_out(self) -> None:
        body = dedent(
            """\
            | Package | Update | Change |
            |---|---|---|
            | lockfile | lockFileMaintenance | All locks refreshed |
            | uv | patch | `0.9.1` → `0.9.2` |
            """,
        )
        assert parse_updates(body) == (Update("uv", "0.9.1", "0.9.2", "patch"),)

    def test_dependabot_s_single_update_is_read_from_its_first_line(self) -> None:
        assert parse_updates(DEPENDABOT) == (Update("cross-spawn", "7.0.6", "7.1.2"),)

    def test_dependabot_s_update_in_a_directory_drops_the_directory(self) -> None:
        body = "Bumps tar from 7.5.23 to 7.5.24 in /docs.\n"
        assert parse_updates(body) == (Update("tar", "7.5.23", "7.5.24"),)

    def test_dependabot_s_group_lists_each_update(self) -> None:
        assert parse_updates(DEPENDABOT_GROUP) == (
            Update("certifi", "2026.7.22", "2026.10.19"),
            Update("pillow", "12.0.0", "12.1.0"),
        )

    def test_a_body_in_neither_form_has_no_update(self) -> None:
        assert parse_updates("Something a person wrote.\n") == ()
        assert parse_updates("") == ()
