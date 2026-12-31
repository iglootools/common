import pytest

from iglootools.foundation.sizes import format_size


@pytest.mark.parametrize(
    ("size", "text"),
    [
        (0, "0 B"),
        (999, "999 B"),
        (1_000, "1.0 kB"),
        (12_345_678, "12 MB"),
        (3_300_000_000, "3.3 GB"),
        (5_000_000_000_000_000, "5000 TB"),
    ],
)
def test_a_size_is_written_in_its_largest_unit(size: int, text: str) -> None:
    assert format_size(size) == text
