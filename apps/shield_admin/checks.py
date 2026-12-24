#!/usr/bin/env python3
"""Device control checks for «درع» (Shield).

Every check reads real state and says where it looked. A check that cannot
determine the answer returns "unknown" with the reason, never "pass". These are
device controls, not a compliance certificate: they support an organisation's
PDPL work, they do not replace it (see docs/APPENDIX-AR.md).

All checks accept a root prefix so the same code can be pointed at a mounted
image during the build (root=/mnt/target) and at the running system (root=/).
"""

import os
import re
import shutil
import subprocess

TELEMETRY_PACKAGES = [
    "popularity-contest", "apport", "whoopsie", "snapd", "ubuntu-report",
    "canonical-livepatch", "kerneloops", "avahi-daemon",
]

STATUS_PASS = "pass"
STATUS_WARN = "warn"
STATUS_FAIL = "fail"
STATUS_UNKNOWN = "unknown"


def _path(root, *parts):
    return os.path.join(root, *parts)


def _read(root, *parts):
    try:
        with open(_path(root, *parts), encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return None


def _installed_packages(root):
    status = _read(root, "var", "lib", "dpkg", "status")
    if status is None:
        return None
    packages = {}
    current = {}
    for block in status.split("\n\n"):
        current = {}
        for line in block.splitlines():
            if line.startswith("Package:"):
                current["name"] = line.split(":", 1)[1].strip()
            elif line.startswith("Status:"):
                current["status"] = line.split(":", 1)[1].strip()
        if current.get("name") and current.get("status", "").endswith("installed"):
            packages[current["name"]] = True
    return packages


def _unit_enabled(root, unit):
    for base in ("etc/systemd/system", "lib/systemd/system", "usr/lib/systemd/system"):
        if os.path.exists(_path(root, base, "multi-user.target.wants", unit)) or \
           os.path.exists(_path(root, base, "sysinit.target.wants", unit)) or \
           os.path.exists(_path(root, base, "sockets.target.wants", unit)):
            return True
    return False


def check_disk_encryption(root="/"):
    """Is the root filesystem on a dm-crypt/LUKS device?"""
    mounts = _read(root, "proc", "mounts")
    if mounts is None:
        return (STATUS_UNKNOWN, "cannot read /proc/mounts under this root")
    root_source = None
    for line in mounts.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[1] == "/":
            root_source = fields[0]
            break
    if not root_source:
        return (STATUS_UNKNOWN, "no '/' entry in /proc/mounts")
    if root_source.startswith("/dev/mapper/"):
        name = root_source.split("/")[-1]
        uuid = _read(root, "sys", "block", "dm", name, "dm", "uuid") if False else None
        if root == "/":
            try:
                out = subprocess.run(["lsblk", "-no", "TYPE", root_source],
                                     capture_output=True, text=True, timeout=5)
                if "crypt" in out.stdout:
                    return (STATUS_PASS, "%s is a dm-crypt device" % root_source)
            except (OSError, subprocess.SubprocessError):
                pass
        crypttab = _read(root, "etc", "crypttab") or ""
        if name in crypttab:
            return (STATUS_PASS, "%s is listed in /etc/crypttab" % root_source)
        return (STATUS_WARN, "%s is a mapper device but encryption could not be confirmed" % root_source)
    if root_source.startswith("/dev/sd") or root_source.startswith("/dev/nvme") or \
       root_source.startswith("/dev/vd"):
        return (STATUS_FAIL, "root is %s, a plain block device with no encryption layer" % root_source)
    if root_source in ("overlay", "tmpfs", "aufs"):
        return (STATUS_UNKNOWN, "root is %s (live or container session, not an installed disk)" % root_source)
    return (STATUS_WARN, "root device %s not recognised as encrypted" % root_source)


def check_auditd(root="/"):
    packages = _installed_packages(root)
    if packages is not None and "auditd" not in packages:
        return (STATUS_FAIL, "auditd is not installed")
    rules = _read(root, "etc", "audit", "rules.d", "shield.rules")
    if rules is None:
        return (STATUS_FAIL, "no /etc/audit/rules.d/shield.rules")
    active_rules = [line for line in rules.splitlines() if line.strip() and not line.startswith("#")]
    if not active_rules:
        return (STATUS_FAIL, "shield.rules exists but has no active rules")
    if not _unit_enabled(root, "auditd.service") and not _unit_enabled(root, "auditd"):
        return (STATUS_WARN, "auditd installed with %d rules but not enabled at boot" % len(active_rules))
    return (STATUS_PASS, "auditd installed, enabled, %d active rules" % len(active_rules))


def check_audit_retention(root="/"):
    conf = _read(root, "etc", "audit", "auditd.conf")
    if conf is None:
        return (STATUS_FAIL, "no /etc/audit/auditd.conf")
    values = {}
    for line in conf.splitlines():
        if "=" in line and not line.strip().startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    max_log = values.get("max_log_file")
    num_logs = values.get("num_logs")
    keep = values.get("max_log_file_action", "").upper()
    try:
        size_ok = int(max_log) >= 8 and int(num_logs) >= 6
    except (TypeError, ValueError):
        return (STATUS_WARN, "max_log_file/num_logs not set as numbers")
    if not size_ok:
        return (STATUS_WARN, "retention is small: max_log_file=%s num_logs=%s" % (max_log, num_logs))
    if keep != "ROTATE":
        return (STATUS_WARN, "rotation policy is %s, expected ROTATE" % (keep or "unset"))
    return (STATUS_PASS, "audit log keeps %s x %s MB with rotation" % (num_logs, max_log))


def check_telemetry(root="/"):
    packages = _installed_packages(root)
    if packages is None:
        return (STATUS_UNKNOWN, "cannot read dpkg status under this root")
    found = sorted(name for name in TELEMETRY_PACKAGES if name in packages)
    if found:
        return (STATUS_FAIL, "telemetry or remote-discovery packages installed: " + ", ".join(found))
    return (STATUS_PASS, "none of the %d known telemetry packages are installed" % len(TELEMETRY_PACKAGES))


def check_local_accounts(root="/"):
    nsswitch = _read(root, "etc", "nsswitch.conf")
    if nsswitch is None:
        return (STATUS_UNKNOWN, "no /etc/nsswitch.conf")
    for line in nsswitch.splitlines():
        if line.startswith("passwd:") or line.startswith("group:"):
            if re.search(r"\b(sss|ldap|winbind|nis)\b", line):
                return (STATUS_FAIL, "remote identity source configured: " + line.strip())
    packages = _installed_packages(root)
    if packages:
        remote = [p for p in ("sssd", "libpam-ldapd", "winbind", "libnss-sss") if p in packages]
        if remote:
            return (STATUS_FAIL, "remote identity packages installed: " + ", ".join(remote))
    if _unit_enabled(root, "sssd.service"):
        return (STATUS_FAIL, "sssd is enabled at boot")
    return (STATUS_PASS, "accounts resolve locally (no sssd/ldap/winbind)")


def check_updates(root="/"):
    auto = _read(root, "etc", "apt", "apt.conf.d", "20auto-upgrades")
    if auto is None:
        return (STATUS_FAIL, "automatic updates are not configured")
    if 'Unattended-Upgrade "1"' not in auto:
        return (STATUS_WARN, "20auto-upgrades exists but unattended upgrades are off")
    if not _unit_enabled(root, "unattended-upgrades.service") and \
       not _unit_enabled(root, "apt-daily-upgrade.timer"):
        return (STATUS_WARN, "unattended upgrades configured, no timer enabled")
    return (STATUS_PASS, "security updates install automatically")


def check_firewall(root="/"):
    for unit in ("nftables.service", "ufw.service", "firewalld.service"):
        if _unit_enabled(root, unit):
            return (STATUS_PASS, "%s enabled at boot" % unit)
    return (STATUS_FAIL, "no firewall unit enabled at boot")


def check_password_policy(root="/"):
    conf = _read(root, "etc", "security", "pwquality.conf")
    if conf is None:
        return (STATUS_FAIL, "no /etc/security/pwquality.conf")
    minlen = None
    for line in conf.splitlines():
        if line.strip().startswith("minlen"):
            try:
                minlen = int(line.split("=", 1)[1].strip())
            except (IndexError, ValueError):
                pass
    if minlen is None:
        return (STATUS_WARN, "pwquality present but minlen not set")
    if minlen < 12:
        return (STATUS_WARN, "minimum password length is %d, recommend 12 or more" % minlen)
    return (STATUS_PASS, "minimum password length %d" % minlen)


def check_swap_encryption(root="/"):
    crypttab = _read(root, "etc", "crypttab") or ""
    swaps = _read(root, "proc", "swaps")
    if swaps is not None:
        lines = [line for line in swaps.splitlines()[1:] if line.strip()]
        if not lines:
            return (STATUS_PASS, "no swap in use")
        # zram swap lives in RAM: it is never written to a disk, so it is not a
        # disk-encryption gap. Reporting it as a failure (which the live image
        # did on 24 Dec) would tell an organisation its machine is exposed when
        # it is not. Real block-device swap that is not on a mapper still fails.
        ram_swap = []
        for line in lines:
            device = line.split()[0]
            if device.startswith("/dev/zram"):
                ram_swap.append(device)
                continue
            if not device.startswith("/dev/mapper/"):
                return (STATUS_FAIL, "swap on %s is not encrypted" % device)
        if ram_swap and len(ram_swap) == len(lines):
            return (STATUS_PASS, "swap is in RAM only (%s), nothing is written to disk"
                    % ", ".join(ram_swap))
        if ram_swap:
            return (STATUS_PASS, "disk swap is encrypted; %s is RAM only"
                    % ", ".join(ram_swap))
        return (STATUS_PASS, "all swap is on encrypted mapper devices")
    if "swap" in crypttab:
        return (STATUS_PASS, "encrypted swap entry in /etc/crypttab")
    return (STATUS_UNKNOWN, "cannot read /proc/swaps under this root and no crypttab swap entry")


def check_time_sync(root="/"):
    for unit in ("systemd-timesyncd.service", "chrony.service", "chronyd.service", "ntp.service"):
        if _unit_enabled(root, unit):
            return (STATUS_PASS, "%s enabled (audit timestamps stay meaningful)" % unit)
    return (STATUS_WARN, "no time synchronisation unit enabled; audit timestamps can drift")


def check_screen_lock(root="/"):
    profile = _read(root, "etc", "dconf", "profile", "user") or ""
    db = _read(root, "etc", "dconf", "db", "local.d", "00-shield")
    if db is None:
        return (STATUS_WARN, "no screen-lock policy in dconf")
    if "lock-delay" in db or "idle-delay" in db:
        return (STATUS_PASS, "screen locks automatically by policy")
    return (STATUS_WARN, "screen-lock policy present but idle/lock delay not set")


def check_disk_full_encryption_hint(root="/"):
    """Does the installer default to encryption (configuration check, not runtime)?"""
    calamares = _read(root, "etc", "calamares", "modules", "partition.conf")
    if calamares is None:
        return (STATUS_UNKNOWN, "no Calamares partition config on this system")
    if re.search(r"^luksGeneration\s*:", calamares, re.M) and \
       re.search(r"^enableLuksAutomatedPartitioning\s*:\s*true", calamares, re.M):
        return (STATUS_PASS, "installer encrypts the disk by default")
    return (STATUS_WARN, "installer encryption default not detected")


CHECKS = [
    ("disk-encryption", "تشفير القرص", "Disk encryption", check_disk_encryption),
    ("auditd", "تدقيق النظام", "Audit daemon", check_auditd),
    ("audit-retention", "الاحتفاظ بالسجلات", "Audit log retention", check_audit_retention),
    ("telemetry", "إزالة القياس عن بعد", "Telemetry removal", check_telemetry),
    ("local-accounts", "حسابات محلية فقط", "Local accounts only", check_local_accounts),
    ("updates", "التحديثات الأمنية", "Automatic security updates", check_updates),
    ("firewall", "الجدار الناري", "Firewall", check_firewall),
    ("password-policy", "سياسة كلمات المرور", "Password policy", check_password_policy),
    ("swap", "تشفير الذاكرة المؤقتة", "Encrypted swap", check_swap_encryption),
    ("time-sync", "مزامنة الوقت", "Time synchronisation", check_time_sync),
    ("screen-lock", "قفل الشاشة", "Automatic screen lock", check_screen_lock),
    ("installer-default", "التشفير الافتراضي في المثبّت", "Installer encryption default",
     check_disk_full_encryption_hint),
]


def run_all(root="/"):
    results = []
    for check_id, title_ar, title_en, func in CHECKS:
        try:
            status, detail = func(root)
        except Exception as exc:  # a broken check must not break the panel
            status, detail = STATUS_UNKNOWN, "check failed: %s" % exc
        results.append({"id": check_id, "title_ar": title_ar, "title_en": title_en,
                        "status": status, "detail": detail})
    return results


def summary(results):
    counts = {STATUS_PASS: 0, STATUS_WARN: 0, STATUS_FAIL: 0, STATUS_UNKNOWN: 0}
    for item in results:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    return counts


if __name__ == "__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    data = run_all(args.root)
    if args.json:
        print(json.dumps({"checks": data, "summary": summary(data)}, ensure_ascii=False, indent=1))
    else:
        for item in data:
            print("%-9s %-22s %s" % (item["status"], item["id"], item["detail"]))
        print(summary(data))

