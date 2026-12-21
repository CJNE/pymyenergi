"""Check the publish workflow's guard: the release tag must match pymyenergi/VERSION."""

import importlib.util
from pathlib import Path

import pymyenergi

ROOT = Path(pymyenergi.__file__).parent.parent
SCRIPT = ROOT / ".github" / "scripts" / "check_release_tag.py"


def load_script():
    spec = importlib.util.spec_from_file_location("check_release_tag", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_matching_tag_passes(tmp_path):
    """Tag 0.3.0 and VERSION 0.3.0 pass."""
    version = tmp_path / "VERSION"
    version.write_text("0.3.0\n")
    assert load_script().main(["0.3.0"], version) == 0


def test_tag_with_v_prefix_is_rejected(tmp_path):
    """Past tags have no leading v, so v0.3.0 is treated as a typo."""
    version = tmp_path / "VERSION"
    version.write_text("0.3.0\n")
    assert load_script().main(["v0.3.0"], version) == 1


def test_different_tag_is_rejected(tmp_path, capsys):
    """Tag 0.3.1 with VERSION 0.3.0 fails and the message names both."""
    version = tmp_path / "VERSION"
    version.write_text("0.3.0\n")
    assert load_script().main(["0.3.1"], version) == 1
    out = capsys.readouterr().out
    assert "0.3.1" in out and "0.3.0" in out


def test_workflow_runs_tests_and_tag_check_before_publishing():
    """The publish job needs the test job, and the tag check runs in the workflow."""
    text = (ROOT / ".github" / "workflows" / "python-publish.yml").read_text()
    assert "needs: [test]" in text
    assert "check_release_tag.py" in text
    assert "environment: pypi" in text
