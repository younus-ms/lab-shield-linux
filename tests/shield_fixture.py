#!/usr/bin/env python3
"""Build a synthetic «درع» root tree for tests and for UI screenshots.

This is test data, not a real system: it is a directory tree that looks like an
installed, hardened Shield machine, so checks.py can be exercised without root
and without a VM. One control is left broken on purpose (a telemetry package
installed) to prove the panel reports failures rather than showing all green.
"""

import os
import sys


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)


def build(root):
    write(os.path.join(root, "etc/os-release"),
          'PRETTY_NAME="درع 0.1 (Debian 12 base)"\nID=debian\n')
    write(os.path.join(root, "proc/mounts"),
          "/dev/mapper/cryptroot / ext4 rw,relatime 0 0\n"
          "tmpfs /run tmpfs rw 0 0\n")
    write(os.path.join(root, "proc/swaps"),
          "Filename\t\t\t\tType\t\tSize\t\tUsed\t\tPriority\n"
          "/dev/mapper/cryptswap                  partition\t4194300\t\t0\t\t-2\n")
    write(os.path.join(root, "etc/crypttab"),
          "cryptroot UUID=1111-2222 none luks,discard\n"
          "cryptswap UUID=3333-4444 /dev/urandom swap,cipher=aes-xts-plain64\n")
    write(os.path.join(root, "etc/nsswitch.conf"),
          "passwd:         files\n"
          "group:          files\n"
          "shadow:         files\n")
    write(os.path.join(root, "etc/apt/apt.conf.d/20auto-upgrades"),
          'APT::Periodic::Update-Package-Lists "1";\n'
          'APT::Periodic::Unattended-Upgrade "1";\n')
    write(os.path.join(root, "etc/security/pwquality.conf"), "minlen = 14\n")
    write(os.path.join(root, "etc/audit/auditd.conf"),
          "max_log_file = 16\nnum_logs = 8\nmax_log_file_action = ROTATE\n"
          "space_left_action = SYSLOG\nadmin_space_left_action = SINGLE\n")
    write(os.path.join(root, "etc/audit/rules.d/shield.rules"),
          "-w /etc/passwd -p wa -k identity\n"
          "-w /etc/shadow -p wa -k identity\n"
          "-a always,exit -F arch=b64 -S execve -k exec\n"
          "-a always,exit -F arch=b64 -S unlink,rename -k files\n")
    write(os.path.join(root, "etc/dconf/profile/user"), "user-db:user\nsystem-db:local\n")
    write(os.path.join(root, "etc/dconf/db/local.d/00-shield"),
          "[org/gnome/desktop/screensaver]\nlock-delay=uint32 0\n"
          "[org/gnome/desktop.session]\nidle-delay=uint32 300\n")
    write(os.path.join(root, "etc/calamares/modules/partition.conf"),
          "efiSystemPartition: /boot/efi\nluksGeneration: luks2\n"
          "enableLuksAutomatedPartitioning: true\n")
    for unit in ("auditd.service", "nftables.service", "unattended-upgrades.service",
                 "systemd-timesyncd.service"):
        write(os.path.join(root, "etc/systemd/system/multi-user.target.wants", unit), "")
    status = []
    for name in ("auditd", "nftables", "unattended-upgrades", "libpam-pwquality",
                 "cryptsetup", "popularity-contest"):
        status.append("Package: %s\nStatus: install ok installed\nVersion: 1\n" % name)
    write(os.path.join(root, "var/lib/dpkg/status"), "\n".join(status))
    write(os.path.join(root, "var/log/audit/audit.log"),
          "type=USER_LOGIN msg=audit(1766490120.789:4103): pid=1201 uid=0 auid=1000 "
          "msg='op=login id=1000 exe=\"/usr/sbin/sshd\" hostname=10.0.0.12 res=success'\n"
          "type=CONFIG_CHANGE msg=audit(1766490180.000:4104): auid=1000 ses=3 "
          "op=add_rule key=\"identity\" list=4 res=1\n")
    return root


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shield-root"
    build(target)
    print("built synthetic shield root at", target)
