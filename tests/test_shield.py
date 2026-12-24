#!/usr/bin/env python3
"""Tests for «درع»: device-control checks and the audit export bundle.

The checks are pointed at a synthetic root (tests/shield_fixture.py), so they
run without root and without a VM. The point of these tests is that the panel
reports what is actually there: break a control, and the check must flip.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "apps", "shield_admin"))
sys.path.insert(0, HERE)

import checks  # noqa: E402
import shield_fixture  # noqa: E402

AUDIT = os.path.join(ROOT, "apps", "audit_export", "audit_export.py")


class ChecksTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="shield-root-")
        shield_fixture.build(self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def by_id(self, results=None):
        results = results or checks.run_all(self.root)
        return {item["id"]: item for item in results}

    def test_hardened_root_passes_everything_but_telemetry(self):
        results = self.by_id()
        self.assertEqual(results["telemetry"]["status"], checks.STATUS_FAIL)
        for key in ("disk-encryption", "auditd", "audit-retention", "local-accounts",
                    "updates", "firewall", "password-policy", "swap", "time-sync",
                    "screen-lock", "installer-default"):
            self.assertEqual(results[key]["status"], checks.STATUS_PASS, key)

    def test_plaintext_root_fails_encryption(self):
        with open(os.path.join(self.root, "proc/mounts"), "w") as handle:
            handle.write("/dev/sda2 / ext4 rw 0 0\n")
        results = self.by_id()
        self.assertEqual(results["disk-encryption"]["status"], checks.STATUS_FAIL)
        self.assertIn("/dev/sda2", results["disk-encryption"]["detail"])

    def test_zram_swap_is_not_a_disk_encryption_gap(self):
        # The live image swaps to zram, which lives in RAM and is never written
        # to a disk. The check called that an unencrypted swap on 24 Dec, which
        # would tell an organisation its machine is exposed when it is not.
        with open(os.path.join(self.root, "proc/swaps"), "w") as handle:
            handle.write("Filename\t\t\t\tType\t\tSize\t\tUsed\t\tPriority\n"
                         "/dev/zram0                              partition\t1999000\t\t0\t\t100\n")
        results = self.by_id()
        self.assertEqual(results["swap"]["status"], checks.STATUS_PASS)
        self.assertIn("RAM", results["swap"]["detail"])

    def test_plain_disk_swap_still_fails(self):
        with open(os.path.join(self.root, "proc/swaps"), "w") as handle:
            handle.write("Filename\t\t\t\tType\t\tSize\t\tUsed\t\tPriority\n"
                         "/dev/sda3                               partition\t4194300\t\t0\t\t-2\n")
        results = self.by_id()
        self.assertEqual(results["swap"]["status"], checks.STATUS_FAIL)
        self.assertIn("/dev/sda3", results["swap"]["detail"])

    def test_missing_rules_fail_audit(self):
        os.remove(os.path.join(self.root, "etc/audit/rules.d/shield.rules"))
        results = self.by_id()
        self.assertEqual(results["auditd"]["status"], checks.STATUS_FAIL)

    def test_empty_rules_fail_audit(self):
        with open(os.path.join(self.root, "etc/audit/rules.d/shield.rules"), "w") as handle:
            handle.write("# only a comment\n")
        self.assertEqual(self.by_id()["auditd"]["status"], checks.STATUS_FAIL)

    def test_remote_identity_fails_local_accounts(self):
        with open(os.path.join(self.root, "etc/nsswitch.conf"), "w") as handle:
            handle.write("passwd: files sss\ngroup: files\n")
        self.assertEqual(self.by_id()["local-accounts"]["status"], checks.STATUS_FAIL)

    def test_missing_dpkg_status_is_unknown_not_pass(self):
        os.remove(os.path.join(self.root, "var/lib/dpkg/status"))
        results = self.by_id()
        self.assertEqual(results["telemetry"]["status"], checks.STATUS_UNKNOWN)

    def test_weak_password_policy_warns(self):
        with open(os.path.join(self.root, "etc/security/pwquality.conf"), "w") as handle:
            handle.write("minlen = 6\n")
        self.assertEqual(self.by_id()["password-policy"]["status"], checks.STATUS_WARN)

    def test_summary_counts_add_up(self):
        results = checks.run_all(self.root)
        summary = checks.summary(results)
        self.assertEqual(sum(summary.values()), len(results))


class AuditExportTest(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.mkdtemp(prefix="audit-export-")
        self.log = os.path.join(self.work, "audit.log")
        with open(self.log, "w", encoding="utf-8") as handle:
            handle.write(
                'type=SYSCALL msg=audit(1766490000.123:4101): arch=c000003e syscall=59 '
                'comm="ls" exe="/usr/bin/ls" key="exec"\n'
                'type=USER_AUTH msg=audit(1766490060.456:4102): pid=1200 uid=0 auid=1000 '
                'msg=\'op=PAM:authentication acct="student1" res=success\'\n'
                'garbage line that is not an audit record\n')
        self.out = os.path.join(self.work, "out")

    def tearDown(self):
        shutil.rmtree(self.work, ignore_errors=True)

    def export(self):
        result = subprocess.run([sys.executable, AUDIT, "export", "--input", self.log,
                                 "--out", self.out], capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout.strip().splitlines()[-1])

    def test_export_and_verify(self):
        info = self.export()
        self.assertEqual(info["records"], 3)
        verify = subprocess.run([sys.executable, AUDIT, "verify", info["bundle"]],
                                capture_output=True, text=True)
        self.assertEqual(verify.returncode, 0, verify.stdout)
        self.assertTrue(json.loads(verify.stdout)["ok"])

    def test_bundle_has_manifest_and_raw_log(self):
        info = self.export()
        with zipfile.ZipFile(info["bundle"]) as archive:
            names = set(archive.namelist())
            self.assertEqual(names, {"manifest.json", "records.jsonl", "raw.log", "README.txt"})
            manifest = json.loads(archive.read("manifest.json"))
            self.assertEqual(manifest["record_count"], 3)
            self.assertIn("records.jsonl", manifest["files"])

    def test_tampering_is_detected(self):
        info = self.export()
        with zipfile.ZipFile(info["bundle"]) as archive:
            items = {name: archive.read(name) for name in archive.namelist()}
        items["records.jsonl"] = items["records.jsonl"].replace(b"student1", b"studentX")
        tampered = os.path.join(self.work, "tampered.zip")
        with zipfile.ZipFile(tampered, "w") as archive:
            for name, data in items.items():
                archive.writestr(name, data)
        verify = subprocess.run([sys.executable, AUDIT, "verify", tampered],
                                capture_output=True, text=True)
        self.assertEqual(verify.returncode, 1)
        self.assertFalse(json.loads(verify.stdout)["ok"])

    def test_since_filter(self):
        result = subprocess.run([sys.executable, AUDIT, "export", "--input", self.log,
                                 "--out", self.out, "--since", "2025-12-23T13:41:30"],
                                capture_output=True, text=True, timeout=120)
        info = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(info["records"], 1)


if __name__ == "__main__":
    unittest.main()

