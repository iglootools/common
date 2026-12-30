import pytest
import typer

from iglootools.cliwiring.invocation import version_or_exit


def test_a_release_not_named_x_y_z_exits_2_and_says_so(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(typer.Exit) as caught:
        version_or_exit("v1.33.0")
    assert caught.value.exit_code == 2
    assert "'v1.33.0'" in capsys.readouterr().err
