#!/usr/bin/env python3
"""Export audit logs as a verifiable bundle.

What the bundle contains:
  records.jsonl   one JSON object per audit record, normalised (time, type, fields)
  raw.log         the original log lines, unchanged, so nothing is lost in parsing
  manifest.json   sha256 of every file, record counts, source path, tool version
  README.txt      how to check the bundle (Arabic and English)

Integrity model, stated plainly: the manifest lets anyone detect a changed file
after export, and the bundle can be signed with a GPG key if one is configured.
It does not prove the logs were not altered before export; that needs the
remote log server or write-once storage the organisation decides on.

Usage:
    audit_export.py export --out /var/lib/shield/exports
    audit_export.py export --input /var/log/audit/audit.log --since 2026-12-01
    audit_export.py verify /var/lib/shield/exports/audit-20261223-120000.zip
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

VERSION = "0.1.0"
DEFAULT_LOG = "/var/log/audit/audit.log"
RECORD_RE = re.compile(r"^type=(\S+)\s+msg=audit\((\d+\.\d+):(\d+)\):\s*(.*)$")
FIELD_RE = re.compile(r"(\w+)=(\"[^\"]*\"|'[^']*'|\S+)")


def parse_line(line):
    line = line.rstrip("\n")
    match = RECORD_RE.match(line)
    if not match:
        return {"raw": line, "parsed": False}
    record_type, epoch, serial, rest = match.groups()
    try:
        when = datetime.datetime.fromtimestamp(float(epoch)).astimezone().isoformat()
    except (ValueError, OSError):
        when = None
    fields = {}
    for key, value in FIELD_RE.findall(rest):
        if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
            value = value[1:-1]
        fields[key] = value
    return {"time": when, "epoch": float(epoch), "type": record_type,
            "serial": int(serial), "fields": fields, "parsed": True, "raw": line}


def read_records(paths, since=None, until=None):
    records = []
    raw_lines = []
    for path in paths:
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    if not line.strip():
                        continue
                    record = parse_line(line)
                    epoch = record.get("epoch")
                    if epoch is not None:
                        if since and epoch < since:
                            continue
                        if until and epoch > until:
                            continue
                    records.append(record)
                    raw_lines.append(line.rstrip("\n"))
        except OSError as exc:
            sys.stderr.write("skip %s: %s\n" % (path, exc))
    return records, raw_lines


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


README = """حزمة سجلات التدقيق / Audit log bundle
=====================================

English
-------
This bundle was produced by audit_export.py {version} at {created}.
Source: {sources}
Records: {count}

Files:
  records.jsonl  normalised audit records, one JSON object per line
  raw.log        the original log lines, unchanged
  manifest.json  sha256 of every file above and the record count

To check that nothing changed after export:
  audit_export.py verify <this file>

A changed file will not match the hash in manifest.json. This detects changes
after export; it cannot prove the logs were untouched before export.

العربية
-------
هذه الحزمة أُنشئت بواسطة audit_export.py إصدار {version} في {created}.
المصدر: {sources}
عدد السجلات: {count}

الملفات:
  records.jsonl  السجلات بصيغة JSON، سجل واحد في كل سطر
  raw.log        الأسطر الأصلية كما هي دون تغيير
  manifest.json  بصمة sha256 لكل ملف وعدد السجلات

للتحقق من أن الملفات لم تتغير بعد التصدير:
  audit_export.py verify <هذا الملف>

أي تغيير في الملفات لن يطابق البصمة في manifest.json. هذا يكشف التغيير بعد
التصدير، ولا يثبت أن السجلات لم تُعدّل قبل التصدير.
"""


def export(args):
    sources = args.input or [DEFAULT_LOG]
    if isinstance(sources, str):
        sources = [sources]
    since = None
    until = None
    if args.since:
        since = datetime.datetime.fromisoformat(args.since).timestamp()
    if args.until:
        until = datetime.datetime.fromisoformat(args.until).timestamp()

    records, raw_lines = read_records(sources, since, until)
    created = datetime.datetime.now().astimezone()
    stamp = created.strftime("%Y%m%d-%H%M%S")
    os.makedirs(args.out, exist_ok=True)
    work = os.path.join(args.out, ".build-" + stamp)
    os.makedirs(work, exist_ok=True)

    records_path = os.path.join(work, "records.jsonl")
    with open(records_path, "w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    raw_path = os.path.join(work, "raw.log")
    with open(raw_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(raw_lines) + ("\n" if raw_lines else ""))
    readme_path = os.path.join(work, "README.txt")
    with open(readme_path, "w", encoding="utf-8") as handle:
        handle.write(README.format(version=VERSION, created=created.isoformat(),
                                   sources=", ".join(sources), count=len(records)))

    manifest = {
        "tool": "audit_export.py",
        "version": VERSION,
        "created": created.isoformat(),
        "sources": sources,
        "record_count": len(records),
        "since": args.since,
        "until": args.until,
        "files": {},
    }
    for name in ("records.jsonl", "raw.log", "README.txt"):
        path = os.path.join(work, name)
        manifest["files"][name] = {"sha256": sha256_file(path),
                                   "size": os.path.getsize(path)}
    manifest_path = os.path.join(work, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=1)

    bundle = os.path.join(args.out, "audit-%s.zip" % stamp)
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in ("manifest.json", "records.jsonl", "raw.log", "README.txt"):
            archive.write(os.path.join(work, name), name)
    shutil.rmtree(work, ignore_errors=True)

    signature = None
    if args.sign_key:
        signature = bundle + ".asc"
        try:
            subprocess.run(["gpg", "--batch", "--yes", "--armor", "--local-user", args.sign_key,
                            "--detach-sign", "--output", signature, bundle],
                           check=True, capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            sys.stderr.write("signing failed: %s\n" % exc)
            signature = None

    print(json.dumps({"bundle": bundle, "records": len(records),
                      "sha256": sha256_file(bundle), "signature": signature},
                     ensure_ascii=False))
    return 0


def verify(bundle_path):
    problems = []
    try:
        with zipfile.ZipFile(bundle_path) as archive:
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
            for name, info in manifest.get("files", {}).items():
                try:
                    data = archive.read(name)
                except KeyError:
                    problems.append("missing file: " + name)
                    continue
                digest = hashlib.sha256(data).hexdigest()
                if digest != info["sha256"]:
                    problems.append("hash mismatch: " + name)
                if len(data) != info["size"]:
                    problems.append("size mismatch: " + name)
    except (OSError, zipfile.BadZipFile, KeyError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 2
    print(json.dumps({"ok": not problems, "problems": problems,
                      "records": manifest.get("record_count")}, ensure_ascii=False))
    return 0 if not problems else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="export and verify audit log bundles")
    sub = parser.add_subparsers(dest="command", required=True)
    p_export = sub.add_parser("export")
    p_export.add_argument("--input", nargs="*", default=None)
    p_export.add_argument("--out", default="/var/lib/shield/exports")
    p_export.add_argument("--since")
    p_export.add_argument("--until")
    p_export.add_argument("--sign-key")
    p_export.set_defaults(func=export)
    p_verify = sub.add_parser("verify")
    p_verify.add_argument("bundle")
    p_verify.set_defaults(func=lambda a: verify(a.bundle))
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
