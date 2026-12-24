"""Check that the documentation covers what the code does."""

import re
from pathlib import Path

import pytest

from pymyenergi.cli import cli
from pymyenergi.libbi import STATES as LIBBI_STATES
from pymyenergi.zappi import PLUG_STATES
from pymyenergi.zappi import ZSH_STATUS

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


@pytest.mark.parametrize(
    "heading, codes",
    [
        ("Detailed Zappi status", ZSH_STATUS),
        ("Libbi status", LIBBI_STATES),
        ("Plug status", PLUG_STATES),
    ],
)
def test_every_code_is_documented(heading, codes):
    """Each status code the library names is in its table in docs/api-fields.md."""
    text = (DOCS / "api-fields.md").read_text()
    section = text.split(f"### {heading}")[1].split("\n### ")[0]
    cells = re.findall(r"^\| ([^|]+) \|", section, flags=re.MULTILINE)
    documented = set(re.findall(r"\w+", " ".join(cells)))
    assert [code for code in codes if str(code) not in documented] == []


def test_links_between_pages_work():
    """Each link to a page or heading in the docs points at something that exists."""
    broken = []
    for page in DOCS.glob("*.md"):
        links = re.findall(r"\]\((?!http)([^)#]*)(?:#([^)]+))?\)", page.read_text())
        for path, anchor in links:
            target = page.parent / path if path else page
            if not target.exists() or (anchor and anchor not in _anchors(target)):
                broken.append(f"{page.name}: {path}#{anchor}")
    assert broken == []


def _anchors(page):
    """The heading anchors GitHub makes for a page."""
    text = re.sub(r"```.*?```", "", page.read_text(), flags=re.DOTALL)
    headings = re.findall(r"^#+ (.+)$", text, flags=re.MULTILINE)
    return {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
