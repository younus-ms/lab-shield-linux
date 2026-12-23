#!/usr/bin/env python3
"""Check every package name in the edition lists against the real Debian archive.

Run before a build: it catches a typo or a package that Debian does not ship
under that name, which otherwise fails late inside live-build. It reads the
published Packages index, so the answer is about the archive as it is now, not
about what a document says.

    verify-packages.py --suite bookworm \
        --list base/live-build/config/package-lists/base.list.chroot \
        --list base/live-build/config/package-lists/arabic.list.chroot
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import importlib.util

spec = importlib.util.spec_from_file_location(
    "mirror_build", os.path.join(os.path.dirname(os.path.abspath(__file__)), "mirror-build.py"))
mirror_build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mirror_build)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", default="bookworm")
    parser.add_argument("--mirror", default=mirror_build.DEFAULT_MIRROR)
    parser.add_argument("--arch", default="amd64")
    parser.add_argument("--components", default="main,non-free-firmware")
    parser.add_argument("--list", action="append", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    index = {}
    for component in args.components.split(","):
        index.update(mirror_build.load_index(args.mirror, args.suite, component, args.arch))

    report = {}
    missing_total = 0
    for path in args.list:
        names = []
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                names.append(line.split()[0])
        missing = [name for name in names if name not in index]
        missing_total += len(missing)
        report[os.path.basename(path)] = {"count": len(names), "missing": missing,
                                          "present": len(names) - len(missing)}
    if args.json:
        print(json.dumps({"suite": args.suite, "report": report, "missing_total": missing_total},
                         ensure_ascii=False, indent=1))
    else:
        for name, item in report.items():
            print("%-28s %3d packages, %d missing %s" %
                  (name, item["count"], len(item["missing"]),
                   (", ".join(item["missing"]) if item["missing"] else "")))
        print("total missing:", missing_total)
    return 0 if missing_total == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
