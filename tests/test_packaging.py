"""Check pyproject.toml: what the package declares is what the code needs."""

import importlib
import tomllib
from pathlib import Path

import pymyenergi

ROOT = Path(pymyenergi.__file__).parent.parent
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]


def test_dependencies_include_every_direct_import():
    """httpx, pycognito and botocore are imported directly, so they are declared."""
    names = {dep.split(">")[0].split("=")[0].strip() for dep in PROJECT["dependencies"]}
    assert {"httpx", "pycognito", "botocore"} <= names


def test_console_script_points_at_a_function():
    """`myenergi` starts pymyenergi.cli:cli, which exists."""
    module, function = PROJECT["scripts"]["myenergi"].split(":")
    assert callable(getattr(importlib.import_module(module), function))
