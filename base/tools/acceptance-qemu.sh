#!/bin/bash
# Boot the ISO in QEMU and check what it reports about itself.
#
# The image runs a self-test at boot (config/hooks/live/0100-labshield-selftest)
# and prints one JSON line to the serial console. This script waits for that
# line, then asserts the things the edition promises:
#   * it booted at all, on the RAM we gave it (2 GB by default)
#   * the installer is present
#   * «معمل»: labhub is running and the offline mirror answers apt
#   * «درع»: LUKS format/open works, auditd is active, the firewall is loaded
#
# It is honest about the limit: this is a live-session test. A full unattended
# install is not automated yet (see docs/VERIFICATION.md).
set -euo pipefail

ISO=""; EDITION=""; LOG="boot.log"; REPORT=""; MEMORY=2048; TIMEOUT=1500; CPUS=2
while [ $# -gt 0 ]; do
	case "$1" in
		--iso) ISO="$2"; shift 2 ;;
		--edition) EDITION="$2"; shift 2 ;;
		--log) LOG="$2"; shift 2 ;;
		--report) REPORT="$2"; shift 2 ;;
		--memory) MEMORY="$2"; shift 2 ;;
		--timeout) TIMEOUT="$2"; shift 2 ;;
		*) echo "unknown option $1" >&2; exit 2 ;;
	esac
done
[ -n "$ISO" ] && [ -f "$ISO" ] || { echo "--iso is required" >&2; exit 2; }
command -v qemu-system-x86_64 >/dev/null 2>&1 || {
	echo "qemu-system-x86_64 is not installed; apt-get install qemu-system-x86" >&2; exit 4; }

ACCEL="tcg"; [ -r /dev/kvm ] && ACCEL="kvm"
echo "== booting $(basename "$ISO") with $MEMORY MB RAM, accel=$ACCEL"
: > "$LOG"

qemu-system-x86_64 \
	-machine q35,accel="$ACCEL" \
	-cpu max -smp "$CPUS" -m "$MEMORY" \
	-cdrom "$ISO" -boot d \
	-display none -vga std \
	-serial "file:$LOG" \
	-netdev user,id=net0 -device e1000,netdev=net0 \
	-no-reboot &
QEMU_PID=$!
cleanup() { kill "$QEMU_PID" 2>/dev/null || true; wait "$QEMU_PID" 2>/dev/null || true; }
trap cleanup EXIT

LINE=""
for _ in $(seq 1 "$TIMEOUT"); do
	LINE=$(grep -m1 "LABSHIELD-SELFTEST:" "$LOG" 2>/dev/null || true)
	[ -n "$LINE" ] && break
	kill -0 "$QEMU_PID" 2>/dev/null || break
	sleep 1
done

if [ -z "$LINE" ]; then
	echo "FAIL: no self-test line after ${TIMEOUT}s; see $LOG" >&2
	exit 1
fi

JSON="${LINE#*LABSHIELD-SELFTEST: }"
echo "== self-test: $JSON"
echo "$JSON" > "${LOG%.log}.json"

python3 - "$JSON" "$EDITION" "$MEMORY" "$REPORT" <<'CHECK'
import json, sys
raw, edition, memory, report = sys.argv[1:5]
data = json.loads(raw)
memory = int(memory)
problems = []
if data.get("edition") != edition:
    problems.append("edition reported %r, expected %r" % (data.get("edition"), edition))
if not data.get("mem_total_mb"):
    problems.append("no MemTotal reported")
elif data["mem_total_mb"] > memory + 64:
    problems.append("image reports %s MB but the VM had %s MB" % (data["mem_total_mb"], memory))
if data.get("locale") != "ar_EG.UTF-8":
    problems.append("default locale is %r" % data.get("locale"))
if "naskh" not in (data.get("font") or "").lower():
    problems.append("Arabic Naskh font not resolved: %r" % data.get("font"))
if not data.get("installer"):
    problems.append("calamares installer not present")
if edition == "lab":
    if data.get("labhub") != "active":
        problems.append("labhub-server is %r" % data.get("labhub"))
    if data.get("mirror") != "ok":
        problems.append("offline mirror check: %s" % data.get("mirror"))
if edition == "shield":
    if data.get("encryption") != "ok":
        problems.append("LUKS check: %s" % data.get("encryption"))
    if data.get("auditd") != "active":
        problems.append("auditd is %r" % data.get("auditd"))
    try:
        if int(data.get("firewall_chains") or 0) < 1:
            problems.append("no nftables chain loaded")
    except (TypeError, ValueError):
        problems.append("firewall state unreadable")
result = {"edition": edition, "ok": not problems, "problems": problems, "selftest": data}
if report:
    with open(report, "w") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=1)
print(json.dumps(result, ensure_ascii=False, indent=1))
sys.exit(0 if not problems else 1)
CHECK
