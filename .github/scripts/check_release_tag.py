"""Fail unless the release tag equals pymyenergi/VERSION.

Usage: python check_release_tag.py <tag>
"""

import sys
from pathlib import Path

VERSION_FILE = Path(__file__).parent.parent.parent / "pymyenergi" / "VERSION"


def main(argv, version_file=VERSION_FILE):
    tag = argv[0]
    version = version_file.read_text().strip()
    if tag != version:
        print(f"Release tag '{tag}' does not match pymyenergi/VERSION '{version}'.")
        return 1
    print(f"Release tag {tag} matches pymyenergi/VERSION.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
