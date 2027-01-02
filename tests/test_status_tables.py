"""The devices give each code the text that docs/api-fields.md has for it.

The codes are checked against the documentation, so a wrong number shows up.
"""

import re
from pathlib import Path

import pytest

from pymyenergi.eddi import Eddi
from pymyenergi.libbi import Libbi
from pymyenergi.zappi import Zappi

FIELDS = Path(__file__).parent.parent / "docs" / "api-fields.md"


def documented(heading, column):
    """Code and text of every row in the tables under a heading."""
    section = FIELDS.read_text().split(f"### {heading} (")[1].split("\n### ")[0]
    rows = []
    for line in re.findall(r"^\| \d.*\|$", section, flags=re.MULTILINE):
        cells = [cell.strip(" `") for cell in line.strip("|").split("|")]
        codes = [int(code) for code in cells[0].split(", ")]
        rows += [(code, cells[column]) for code in codes]
    return rows


@pytest.mark.parametrize(("code", "text"), documented("Libbi status", -1))
def test_libbi_status(code, text):
    """A code that the library does not name is unknown."""
    expected = None if text == "None" else text

    assert Libbi(None, 1, {"sta": code}).status == expected


@pytest.mark.parametrize(
    ("code", "text"),
    # The text of code 6 depends on more fields, see test_zappi_app_status.py
    [row for row in documented("Detailed Zappi status", 1) if row[0] != 6],
)
def test_zappi_app_status(code, text):
    """The detailed status has the text of the myenergi app."""
    assert Zappi(None, 1, {"zsh": code}).app_status == text


@pytest.mark.parametrize(
    ("device", "column"), [(Zappi, 1), (Eddi, 2)], ids=["zappi", "eddi"]
)
def test_status(device, column):
    """The short status. The documentation may add a remark after the name."""
    for code, text in documented("Status", column):
        name = text.split(".")[0] or None
        assert device(None, 1, {"sta": code}).status == name


def test_the_tables_were_found():
    """A changed layout of the documentation must not leave these tests empty."""
    assert len(documented("Libbi status", -1)) > 70
    assert len(documented("Detailed Zappi status", 1)) > 35
    assert len(documented("Status", 1)) == 5
