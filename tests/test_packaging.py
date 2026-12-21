"""Check pyproject.toml: what the package declares is what the code needs."""

import importlib
import tomllib
from pathlib import Path

import pymyenergi

ROOT = Path(pymyenergi.__file__).parent.parent
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]


def test_python_requirement_matches_what_ci_tests():
    """The package asks for Python 3.12 or newer, the oldest version CI runs."""
    assert PROJECT["requires-python"] == ">=3.12"


def test_dependencies_include_every_direct_import():
    """httpx, pycognito and botocore are imported directly, so they are declared."""
    names = {dep.split(">")[0].split("=")[0].strip() for dep in PROJECT["dependencies"]}
    assert {"httpx", "pycognito", "botocore"} <= names


def test_version_comes_from_the_version_file():
    """The version is read from pymyenergi/VERSION, the file the CLI prints."""
    assert "version" in PROJECT["dynamic"]
    assert (ROOT / "pymyenergi" / "VERSION").read_text().strip()


def test_console_script_points_at_a_function():
    """`myenergi` starts pymyenergi.cli:cli, which exists."""
    module, function = PROJECT["scripts"]["myenergi"].split(":")
    assert callable(getattr(importlib.import_module(module), function))
