#!/usr/bin/env python3
"""Build an offline Debian package mirror for a lab with weak or no internet.

How it works: it reads the Debian package index for one suite, resolves the
dependencies of the packages you ask for, downloads only those .deb files, and
writes a proper apt repository (pool/ + dists/<name>/<component>/binary-<arch>/
+ Packages.gz + Release). The result is a directory: serve it with nginx from
the lab server, or copy it to a USB disk as a plain folder (tar if you like) and
point a machine's sources at it. A machine with no internet can then install and
upgrade from it.

Deliberately simple in one place: it takes the first alternative of a
dependency (a | b) and does not do version arithmetic. For a teaching lab that
is enough; the unresolved list tells you what it could not place, so nothing
is silently dropped.

    mirror-build.py --suite bookworm --packages-file base/package-lists/lab.list.chroot \
        --out /srv/lab-mirror
    mirror-build.py --verify /srv/lab-mirror
"""

import argparse
import gzip
import hashlib
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from collections import deque

DEFAULT_MIRROR = "http://deb.debian.org/debian"
VERSION = "0.3.0"


def fetch(url, dest=None, timeout=60):
    request = urllib.request.Request(url, headers={"User-Agent": "lab-mirror/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = response.read()
    if dest:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as handle:
            handle.write(data)
    return data


def load_index(mirror, suite, component, arch):
    url = "%s/dists/%s/%s/binary-%s/Packages.xz" % (mirror, suite, component, arch)
    sys.stderr.write("index: %s\n" % url)
    raw = fetch(url)
    text = lzma.decompress(raw).decode("utf-8", "replace")
    packages = {}
    for stanza in text.split("\n\n"):
        if not stanza.strip():
            continue
        fields = {}
        key = None
        for line in stanza.splitlines():
            if line.startswith(" ") and key:
                fields[key] += " " + line.strip()
            elif ":" in line:
                key, _, value = line.partition(":")
                fields[key.strip()] = value.strip()
        name = fields.get("Package")
        if not name:
            continue
        fields["_component"] = component
        packages.setdefault(name, []).append(fields)
    sys.stderr.write("index: %d package names, %d stanzas\n" %
                     (len(packages), sum(len(v) for v in packages.values())))
    return packages


def version_key(version):
    # crude but adequate ordering: numeric parts compared as numbers
    return [int(part) if part.isdigit() else part
            for part in re.split(r"([0-9]+)", version or "0")]


def pick(packages, name):
    candidates = packages.get(name)
    if not candidates:
        return None
    return max(candidates, key=lambda item: version_key(item.get("Version", "0")))


def provides_map(packages):
    mapping = {}
    for name, stanzas in packages.items():
        for stanza in stanzas:
            for provided in (stanza.get("Provides") or "").split(","):
                token = provided.strip().split("(")[0].strip()
                if token:
                    mapping.setdefault(token, name)
    return mapping


def parse_deps(field):
    deps = []
    if not field:
        return deps
    for group in field.split(","):
        alternatives = [alt.strip().split("(")[0].split("[")[0].strip()
                        for alt in group.split("|")]
        alternatives = [alt for alt in alternatives if alt]
        if alternatives:
            deps.append(alternatives)
    return deps


def resolve(packages, wanted):
    provided = provides_map(packages)
    chosen = {}
    unresolved = set()
    queue = deque((name, "requested") for name in wanted)
    while queue:
        name, origin = queue.popleft()
        if name in chosen or name in unresolved:
            continue
        stanza = pick(packages, name)
        if stanza is None and name in provided:
            name = provided[name]
            stanza = pick(packages, name)
        if stanza is None:
            unresolved.add(name)
            continue
        chosen[name] = stanza
        for alternatives in parse_deps(stanza.get("Pre-Depends")) + parse_deps(stanza.get("Depends")):
            for alt in alternatives:
                alt = alt.split(":")[0]
                if alt in chosen:
                    break
                if pick(packages, alt) or alt in provided:
                    queue.append((alt, name))
                    break
            else:
                unresolved.add(" | ".join(alternatives))
    return chosen, unresolved


def build(args):
    out = os.path.abspath(args.out)
    components = args.components.split(",")
    indexes = {}
    for component in components:
        indexes.update(load_index(args.mirror, args.suite, component, args.arch))

    wanted = []
    for path in args.packages_file:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                wanted.append(line.split()[0])
    if args.packages:
        wanted.extend(args.packages)
    sys.stderr.write("requested: %d packages\n" % len(wanted))

    chosen, unresolved = resolve(indexes, wanted)
    sys.stderr.write("resolved: %d packages, unresolved: %d\n" % (len(chosen), len(unresolved)))
    for item in sorted(unresolved):
        sys.stderr.write("  unresolved: %s\n" % item)

    pool = os.path.join(out, "pool", args.suite, "main")
    os.makedirs(pool, exist_ok=True)
    total = 0
    failures = []
    for position, (name, stanza) in enumerate(sorted(chosen.items()), 1):
        filename = stanza.get("Filename")
        if not filename:
            failures.append((name, "no Filename field"))
            continue
        local = os.path.join(pool, os.path.basename(filename))
        expected = stanza.get("SHA256")
        if os.path.exists(local) and expected:
            if sha256_file(local) == expected:
                total += int(stanza.get("Size") or 0)
                continue
        try:
            data = fetch("%s/%s" % (args.mirror, filename))
        except Exception as exc:
            failures.append((name, str(exc)))
            continue
        if expected and hashlib.sha256(data).hexdigest() != expected:
            failures.append((name, "sha256 mismatch"))
            continue
        with open(local, "wb") as handle:
            handle.write(data)
        total += len(data)
        if position % 50 == 0:
            sys.stderr.write("downloaded %d/%d\n" % (position, len(chosen)))

    dist = os.path.join(out, "dists", args.name, "main", "binary-%s" % args.arch)
    os.makedirs(dist, exist_ok=True)
    scan = subprocess.run(["dpkg-scanpackages", "--multiversion", "pool"],
                          cwd=out, capture_output=True, text=True)
    if scan.returncode != 0:
        sys.stderr.write(scan.stderr[-800:])
        return 2
    packages_text = scan.stdout
    with gzip.open(os.path.join(dist, "Packages.gz"), "wb") as handle:
        handle.write(packages_text.encode())
    with open(os.path.join(dist, "Packages"), "w", encoding="utf-8") as handle:
        handle.write(packages_text)

    release = ["Origin: %s" % args.name, "Label: %s" % args.name,
               "Suite: %s" % args.name, "Codename: %s" % args.name,
               "Debian-Suite: %s" % args.suite,
               "Architectures: %s" % args.arch, "Components: main",
               "Description: offline lab mirror built by mirror-build.py %s" % VERSION,
               "Date: %s" % subprocess.run(["date", "-Ru"], capture_output=True, text=True).stdout.strip(),
               "MD5Sum:"]
    sums = []
    for name in ("Packages", "Packages.gz"):
        path = os.path.join(dist, name)
        data = open(path, "rb").read()
        sums.append(("MD5Sum", hashlib.md5(data).hexdigest(), len(data), "main/binary-%s/%s" % (args.arch, name)))
        sums.append(("SHA256", hashlib.sha256(data).hexdigest(), len(data), "main/binary-%s/%s" % (args.arch, name)))
    for algorithm, digest, size, path in sums:
        if algorithm == "MD5Sum":
            release.append(" %s %16d %s" % (digest, size, path))
    release.append("SHA256:")
    for algorithm, digest, size, path in sums:
        if algorithm == "SHA256":
            release.append(" %s %16d %s" % (digest, size, path))
    with open(os.path.join(out, "dists", args.name, "Release"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(release) + "\n")

    summary = {"out": out, "suite": args.suite, "name": args.name,
               "packages_resolved": len(chosen), "unresolved": sorted(unresolved),
               "download_failures": failures, "total_bytes": total,
               "repo_url": "deb [trusted=yes] file://%s %s main" % (out, args.name)}
    with open(os.path.join(out, "mirror-manifest.json"), "w", encoding="utf-8") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0 if not failures else 1


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify(path):
    """Check the repo structure is self-consistent."""
    problems = []
    manifest_path = os.path.join(path, "mirror-manifest.json")
    if not os.path.exists(manifest_path):
        problems.append("no mirror-manifest.json")
    for name in ("Packages", "Packages.gz", "Release"):
        target = os.path.join(path, "dists")
        found = []
        for base, _, files in os.walk(target):
            if name in files:
                found.append(os.path.join(base, name))
        if not found:
            problems.append("missing %s" % name)
    debs = 0
    for base, _, files in os.walk(os.path.join(path, "pool")):
        debs += sum(1 for f in files if f.endswith(".deb"))
    if debs == 0:
        problems.append("no .deb files in pool/")
    print(json.dumps({"ok": not problems, "problems": problems, "debs": debs}, ensure_ascii=False))
    return 0 if not problems else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="build an offline Debian mirror")
    parser.add_argument("--suite", default="bookworm")
    parser.add_argument("--mirror", default=DEFAULT_MIRROR)
    parser.add_argument("--components", default="main")
    parser.add_argument("--arch", default="amd64")
    parser.add_argument("--name", default="lab")
    parser.add_argument("--out", default="/srv/lab-mirror")
    parser.add_argument("--packages-file", action="append", default=[])
    parser.add_argument("--packages", nargs="*", default=[])
    parser.add_argument("--verify", metavar="PATH")
    args = parser.parse_args(argv)
    if args.verify:
        return verify(args.verify)
    return build(args)


if __name__ == "__main__":
    sys.exit(main())
