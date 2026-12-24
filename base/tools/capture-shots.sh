#!/bin/bash
# Boot an ISO with a display attached and photograph the guest's own screen.
#
# The point is evidence, not decoration: QEMU keeps the guest's framebuffer, so
# a screendump shows exactly what a person sitting in front of the machine would
# see at that moment, including a login prompt or a black screen when that is
# what the image really does. Frames are taken on a schedule so a boot that
# never reaches the desktop is still diagnosable.
#
#   sudo base/tools/capture-shots.sh --iso dist/lab.iso --edition lab --out shots

set -u

ISO=""
EDITION=""
OUT=""
TIMEOUT=300
MEMORY=2048
CPUS=2

usage() {
	echo "usage: $0 --iso FILE --edition lab|shield --out DIR [--timeout SEC] [--memory MB]" >&2
}

while [ $# -gt 0 ]; do
	case "$1" in
		--iso) ISO="$2"; shift 2 ;;
		--edition) EDITION="$2"; shift 2 ;;
		--out) OUT="$2"; shift 2 ;;
		--timeout) TIMEOUT="$2"; shift 2 ;;
		--memory) MEMORY="$2"; shift 2 ;;
		-h|--help) usage; exit 0 ;;
		*) echo "unknown option: $1" >&2; usage; exit 2 ;;
	esac
done

[ -n "$ISO" ] || { echo "--iso is required" >&2; exit 3; }
[ -f "$ISO" ] || { echo "no ISO at $ISO" >&2; exit 3; }
[ -n "$EDITION" ] || { echo "--edition is required" >&2; exit 3; }
[ -n "$OUT" ] || { echo "--out is required" >&2; exit 3; }
command -v qemu-system-x86_64 >/dev/null 2>&1 || {
	echo "qemu-system-x86_64 is not installed; apt-get install qemu-system-x86" >&2
	exit 4
}

mkdir -p "$OUT" || exit 3
LOG="$OUT/$EDITION-serial.log"
MON="$OUT/$EDITION.mon"
: > "$LOG"

# Talk to qemu's monitor: this is how the boot menu gets its Enter and how the
# screen gets photographed.
mon() {
	python3 - "$MON" "$1" <<'PY' || true
import socket, sys, time
path, cmd = sys.argv[1], sys.argv[2]
try:
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(4)
    sock.connect(path)
    time.sleep(0.15)
    try:
        sock.recv(65536)
    except OSError:
        pass
    sock.sendall((cmd + "\n").encode())
    time.sleep(0.35)
    data = b""
    try:
        data = sock.recv(65536)
    except OSError:
        pass
    sock.close()
    print("   monitor: %s -> %s" % (cmd, data.decode("utf-8", "replace").replace("\r", " ").strip()[:200]))
except OSError as exc:
    print("   monitor: %s failed (%s)" % (cmd, exc))
PY
}

shot() {
	local name="$1"
	local file="$OUT/$EDITION-$name.ppm"
	mon "screendump $file"
	if [ -s "$file" ]; then
		echo "== captured $file ($(wc -c < "$file") bytes)"
	else
		echo "== no frame at $name"
	fi
}

rm -f "$MON"
echo "== booting $(basename "$ISO") for $EDITION with ${MEMORY} MB RAM"
qemu-system-x86_64 \
	-machine "pc,accel=kvm:tcg" \
	-smp "$CPUS" -m "$MEMORY" \
	-cdrom "$ISO" -boot "order=d,menu=off" \
	-display none -vga std \
	-serial "file:$LOG" \
	-monitor "unix:$MON,server,nowait" \
	-netdev user,id=net0 -device e1000,netdev=net0 \
	-no-reboot >> "$OUT/$EDITION-qemu.log" 2>&1 &
pid=$!

waited=0
while [ "$waited" -lt "$TIMEOUT" ]; do
	if ! kill -0 "$pid" 2>/dev/null; then
		echo "== qemu exited after ${waited}s"
		break
	fi
	case "$waited" in
		6) mon "info status" ;;
		15|20|30|45|60) mon "sendkey ret" ;;
		90|120|150|180|210|240|270) shot "t${waited}" ;;
	esac
	sleep 1
	waited=$((waited + 1))
	if [ $((waited % 60)) -eq 0 ]; then
		echo "== ${waited}s; serial tail: $(tail -c 200 "$LOG" 2>/dev/null | tr '\n' '|' | tail -c 160)"
	fi
done

kill "$pid" 2>/dev/null || true
wait "$pid" 2>/dev/null || true

echo "== frames for $EDITION:"
ls -l "$OUT/$EDITION"-t*.ppm 2>/dev/null || echo "   none"
exit 0
