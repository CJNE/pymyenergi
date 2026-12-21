import pytest

from pymyenergi.zappi import Zappi


@pytest.mark.parametrize(
    "data,expected",
    [
        ({"dat": "25-08-2021", "dst": 1}, True),
        ({"dat": "25-12-2021", "dst": 0}, False),
        ({"dat": "25-08-2021"}, False),
    ],
)
def test_is_dst_reads_the_dst_flag(data, expected):
    """`dst` is the daylight saving flag; `dat` is the date and says nothing about it."""
    assert Zappi(None, 16042300, data).is_dst is expected
