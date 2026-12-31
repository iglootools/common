import pytest

from iglootools.foundation.versions import InvalidVersionError, parse_version


def test_a_version_reads_and_prints_as_x_y_z() -> None:
    version = parse_version("6.18.0")
    assert str(version) == "6.18.0"
    assert version.tag == "v6.18.0"
    assert version.plugin_tag == "iglootools--v6.18.0"


def test_versions_compare_in_release_order() -> None:
    assert parse_version("6.9.0") < parse_version("6.10.0") < parse_version("10.0.0")


@pytest.mark.parametrize(
    "text",
    ["", "v1.33.0", "1.33", "1.33.0.1", "1.33.0\n", "1.x.0"],
)
def test_anything_else_is_refused(text: str) -> None:
    with pytest.raises(InvalidVersionError) as caught:
        parse_version(text)
    assert caught.value.text == text
