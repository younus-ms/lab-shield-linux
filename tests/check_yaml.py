#!/usr/bin/env python3
"""Parse every YAML file we ship, so a typo fails the lint step, not the build."""

import glob
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PATTERNS = [
    "base/live-build/calamares/**/*.conf",
    "base/live-build/calamares/**/*.desc",
    "editions/*/live-build/calamares/**/*.conf",
    ".github/workflows/*.yml",
]


def main():
    files = []
    for pattern in PATTERNS:
        files.extend(glob.glob(os.path.join(ROOT, pattern), recursive=True))
    bad = 0
    for path in sorted(files):
        try:
            with open(path, encoding="utf-8") as handle:
                # comment-only files are valid YAML and Calamares accepts them
                list(yaml.safe_load_all(handle))
        except Exception as exc:
            bad += 1
            print("BAD %s: %s" % (os.path.relpath(path, ROOT), exc))
    print("checked %d yaml files, %d bad" % (len(files), bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
