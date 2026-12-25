#!/bin/bash
# Boot an ISO with a display attached and photograph the guest's own screen.
#
# A real display device is attached (VNC on the loopback interface, no window)
# rather than "-display none": with no display at all the framebuffer came back
# black even for the boot menu, so there was nothing to photograph.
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
TIMEOUT=420
MEMORY=2048
CPUS=2
VGA="std"
SAFE=0
TAG=""

usage() {
	echo "usage: $0 --iso FILE --edition lab|shield --out DIR [--timeout SEC] [--memory MB] [--vga std|virtio] [--safe] [--tag NAME]" >&2
}

while [ $# -gt 0 ]; do
	case "$1" in
		--iso) ISO="$2"; shift 2 ;;
		--edition) EDITION="$2"; shift 2 ;;
		--out) OUT="$2"; shift 2 ;;
		--timeout) TIMEOUT="$2"; shift 2 ;;
		--memory) MEMORY="$2"; shift 2 ;;
		--vga) VGA="$2"; shift 2 ;;
		--safe) SAFE=1; shift ;;
		--tag) TAG="$2"; shift 2 ;;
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
	local file="$OUT/$EDITION${TAG:+-$TAG}-$name.ppm"
	mon "screendump $file"
	if [ -s "$file" ]; then
		echo "== captured $file ($(wc -c < "$file") bytes)"
	else
		echo "== no frame at $name"
	fi
}

# Type a line of text into whatever window has focus, one key at a time. QEMU
# names keys rather than characters, so the few characters this script needs
# are mapped by hand and anything else is skipped.
send_text() {
	local text="$1" i ch key
	i=0
	while [ "$i" -lt "${#text}" ]; do
		ch="${text:$i:1}"
		case "$ch" in
			' ') key=spc ;;
			'-') key=minus ;;
			'|') key=shift-backslash ;;
			'>') key=shift-period ;;
			'/') key=slash ;;
			'.') key=period ;;
			'_') key=shift-minus ;;
			':') key=shift-semicolon ;;
			'=') key=equal ;;
			'"') key=shift-apostrophe ;;
			[a-z0-9]) key="$ch" ;;
			[A-Z]) key="shift-$(printf '%s' "$ch" | tr 'A-Z' 'a-z')" ;;
			*) key="" ;;
		esac
		[ -n "$key" ] && mon "sendkey $key"
		i=$((i + 1))
	done
}

# Show the edition marker on the guest's own screen, so a photograph of the
# desktop can be told apart from the other edition's identical desktop.
edition_proof() {
	mon "sendkey ctrl-alt-t"
	sleep 3
	send_text "cat /etc/labshield/edition /etc/labshield/version"
	mon "sendkey ret"
	sleep 2
}

# The «درع» panel asks for its admin password with HTTP basic auth, and that
# password is generated at first boot and printed to the journal. Nothing is
# stored anywhere to make this repeatable, deliberately: a known default
# credential in a compliance product would be the first thing a reviewer flags.
# So the password is read out of the guest's own journal and typed in.
shield_login() {
	local pass=""
	pass=$(grep -oE 'generated admin password for [^:]+: [^ ]+' "$LOG" 2>/dev/null | tail -1 | awk '{print $NF}')
	if [ -z "$pass" ]; then
		echo "== password is not on the console; asking the guest to print it there"
		mon "sendkey ctrl-alt-t"
		sleep 3
		send_text 'sudo sh -c "journalctl -u shield-admin|head -5>/dev/ttyS0"'
		mon "sendkey ret"
		sleep 5
		pass=$(grep -oE 'generated admin password for [^:]+: [^ ]+' "$LOG" 2>/dev/null | tail -1 | awk '{print $NF}')
	fi
	if [ -z "$pass" ]; then
		echo "== could not read the admin password; the panel will stay at its prompt"
		return 1
	fi
	echo "== clicking into the panel's username field, then typing the password"
	# The keystrokes alone never landed: the page shows its own login form with
	# the caret already in the username field, but nothing arrives, so the
	# browser window has no keyboard focus in the guest. A click gives it focus.
	# The guest mouse is relative, so the pointer is pushed into the top-left
	# corner first (a big negative move clamps there) and then stepped onto the
	# field, which sits at a fixed place in the 1280x800 frame.
	mon "mouse_move -3000 -3000"
	sleep 1
	mon "mouse_move 1030 271"
	sleep 1
	mon "mouse_button 1"
	sleep 1
	mon "mouse_button 0"
	sleep 2
	echo "== typing the generated admin password into the panel"
	# The panel now carries its own login form instead of asking through the
	# browser's credential dialog: the username field has autofocus, so the
	# keystrokes land in the page. No window switch - alt-tab here used to move
	# focus to the terminal and the password went nowhere.
	send_text "admin"
	sleep 1
	mon "sendkey tab"
	sleep 1
	send_text "$pass"
	sleep 1
	mon "sendkey ret"
	sleep 10
	return 0
}

rm -f "$MON"
echo "== booting $(basename "$ISO") for $EDITION with ${MEMORY} MB RAM"
qemu-system-x86_64 \
	-machine "pc,accel=kvm:tcg" \
	-smp "$CPUS" -m "$MEMORY" \
	-cdrom "$ISO" -boot "order=d,menu=off" \
	-vnc 127.0.0.1:9 -vga "$VGA" \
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
		12) [ "$SAFE" = "1" ] && mon "sendkey down" ;;
		15|20|30|45|60) mon "sendkey ret" ;;
		90|120|150|180|210|240|270|300|330|360|390) shot "t${waited}" ;;
		250) [ "$EDITION" = "shield" ] && shield_login ;;
		# Try again later: the first attempt lands while the browser may still be
		# starting, and the panel asks for its password again on a refresh.
		330) [ "$EDITION" = "shield" ] && shield_login ;;
		# A frame that proves which edition is running: the same desktop comes
		# from both ISOs, so the picture has to carry the marker itself. Only for
		# the lab edition, because on shield the panel in the browser already
		# says which edition it is and typing there would dismiss it.
		310) [ "$EDITION" = "lab" ] && edition_proof ;;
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
ls -l "$OUT/$EDITION${TAG:+-$TAG}"-t*.ppm 2>/dev/null || echo "   none"

# What the guest itself said about the graphical session. This is the evidence
# that decides whether a black frame means "X never started" or "X is up and
# nothing painted", and it is written out rather than guessed at.
echo "== what the guest said about the display (${EDITION}${TAG:+ $TAG}):"
grep -inE 'lightdm|xfce|Xorg|\(EE\)|\(WW\)|greeter|display-manager|drm|fb0|modeset' "$LOG" 2>/dev/null | tail -40 || echo "   nothing in the serial log mentions the display"
exit 0

