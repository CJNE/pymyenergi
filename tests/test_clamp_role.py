"""The role of a clamp, as set up in the myenergi app."""

import pytest

from pymyenergi.base_device import CT


@pytest.mark.parametrize(
    ("name", "is_grid", "is_generation"),
    [
        ("Grid", True, False),
        ("Generation", False, True),
        ("Internal Load", False, False),
        ("None", False, False),
    ],
)
def test_clamp_role(name, is_grid, is_generation):
    """The name of a clamp says what it measures."""
    clamp = CT(name)

    assert clamp.is_grid is is_grid
    assert clamp.is_generation is is_generation
