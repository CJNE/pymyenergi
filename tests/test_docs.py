"""Check that the documentation covers what the code does."""

import re
from pathlib import Path

import pytest

from pymyenergi.cli import cli

ROOT = Path(__file__).parent.parent
DOCS = ROOT / "docs"


@pytest.mark.parametrize("command", ["tariff", "zappi", "eddi", "harvi", "libbi"])
def test_every_cli_action_is_documented(command, monkeypatch, capsys):
    """Each action that `myenergi <command> --help` offers is in docs/cli.md."""
    monkeypatch.setattr("sys.argv", ["myenergi", command, "--help"])
    with pytest.raises(SystemExit):
        cli()
    actions = re.search(r"\{(.+?)\}", capsys.readouterr().out).group(1).split(",")

    text = (DOCS / "cli.md").read_text()
    section = text.split(f"## `myenergi {command}`")[1].split("\n## ")[0]
    assert [a for a in actions if f"| `{a}` |" not in section] == []


def test_every_endpoint_is_documented():
    """Each myenergi endpoint in the code is in docs/api.md."""
    code = "".join(p.read_text() for p in (ROOT / "pymyenergi").glob("*.py"))
    endpoints = set(re.findall(r"/cgi-[a-z-]*[a-z]|/api/\w+(?:/\w+)*", code))
    endpoints |= set(re.findall(r'"(device\.\w+\.\w+)"', code))
    assert len(endpoints) > 20

    text = (DOCS / "api.md").read_text()
    assert sorted(e for e in endpoints if e not in text) == []
