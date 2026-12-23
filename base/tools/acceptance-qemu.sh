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
# It tries hardware acceleration first and falls back to emulation, because a
# runner can expose /dev/kvm without letting a guest use it.
#
# Honest limit: this is a live-session test. A full unattended install is not
# automated yet (see docs/VERIFICATION.md).
set -uo pipefail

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

if [ -z "$ISO" ] || [ ! -f "$ISO" ]; then
	echo "--iso is required and must exist (got '$ISO')" >&2
	exit 2
fi
if ! command -v qemu-system-x86_64 >/dev/null 2>&1; then
	echo "qemu-system-x86_64 is not installed; apt-get install qemu-system-x86" >&2
	exit 4
fi

mkdir -p "$(dirname "$LOG")"
: > "$LOG"

boot_with() {
	local accel="$1"
	echo "== booting $(basename "$ISO") with $MEMORY MB RAM, accel=$accel, timeout ${TIMEOUT}s"
	echo "== qemu accel=$accel" >> "$LOG"
	qemu-system-x86_64 \
		-machine "q35,accel=$accel" \
		-smp "$CPUS" -m "$MEMORY" \
		-cdrom "$ISO" -boot d \
		-display none -vga std \
		-serial "file:$LOG" \
		-netdev user,id=net0 -device e1000,netdev=net0 \
		-no-reboot >> "$LOG" 2>&1 &
	local pid=$!
	local waited=0
	while [ "$waited" -lt "$TIMEOUT" ]; do
		if grep -q "LABSHIELD-SELFTEST:" "$LOG" 2>/dev/null; then
			kill "$pid" 2>/dev/null || true
			wait "$pid" 2>/dev/null || true
			return 0
		fi
		if ! kill -0 "$pid" 2>/dev/null; then
			echo "== qemu exited after ${waited}s (accel=$accel)"
			return 1
		fi
		sleep 1
		waited=$((waited + 1))
	done
	kill "$pid" 2>/dev/null || true
	wait "$pid" 2>/dev/null || true
	echo "== timeout after ${TIMEOUT}s (accel=$accel)"
	return 1
}

BOOTED=0
if [ -r /dev/kvm ]; then
	boot_with kvm && BOOTED=1
	if [ "$BOOTED" -eq 0 ]; then
		echo "== retrying without hardware acceleration"
		boot_with tcg && BOOTED=1
	fi
else
	boot_with tcg && BOOTED=1
fi

LINE=$(grep -m1 "LABSHIELD-SELFTEST:" "$LOG" 2>/dev/null || true)
if [ -z "$LINE" ]; then
	echo "FAIL: the image never reported its self-test line; see $LOG" >&2
	tail -40 "$LOG" >&2 || true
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
