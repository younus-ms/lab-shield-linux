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
# The image asks which language to use before the desktop starts. --lang picks
# one by answering that question the way a person would, so the same ISO can be
# photographed in English and in Arabic:
#
#   sudo base/tools/capture-shots.sh --iso dist/lab.iso --edition lab \
#        --out shots --lang en --tag en
#
# Without --lang the default language is accepted and the run continues as
# before.

set -u

ISO=""
EDITION=""
OUT=""
TIMEOUT=360
MEMORY=2048
CPUS=2
VGA="std"
SAFE=0
TAG=""
LANG_PICK=""
SYS_PICK=""
PROG_PICK=""

usage() {
	echo "usage: $0 --iso FILE --edition lab|shield --out DIR [--timeout SEC] [--memory MB] [--vga std|virtio] [--safe] [--tag NAME] [--lang en|ar]" >&2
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
		--lang) LANG_PICK="$2"; shift 2 ;;
		--system-lang) SYS_PICK="$2"; shift 2 ;;
		--program-lang) PROG_PICK="$2"; shift 2 ;;
		-h|--help) usage; exit 0 ;;
		*) echo "unknown option: $1" >&2; usage; exit 2 ;;
	esac
done

[ -n "$ISO" ] || { echo "--iso is required" >&2; exit 3; }
[ -f "$ISO" ] || { echo "no ISO at $ISO" >&2; exit 3; }
[ -n "$EDITION" ] || { echo "--edition is required" >&2; exit 3; }
[ -n "$OUT" ] || { echo "--out is required" >&2; exit 3; }
case "$LANG_PICK" in ""|en|ar) ;; *) echo "--lang must be en or ar" >&2; exit 2 ;; esac
case "$SYS_PICK" in ""|en|ar) ;; *) echo "--system-lang must be en or ar" >&2; exit 2 ;; esac
case "$PROG_PICK" in ""|en|ar) ;; *) echo "--program-lang must be en or ar" >&2; exit 2 ;; esac
# --lang sets both, for the plain "everything in one language" run
[ -n "$LANG_PICK" ] && [ -z "$SYS_PICK" ] && SYS_PICK="$LANG_PICK"
[ -n "$LANG_PICK" ] && [ -z "$PROG_PICK" ] && PROG_PICK="$LANG_PICK"
command -v qemu-system-x86_64 >/dev/null 2>&1 || {
	echo "qemu-system-x86_64 is not installed; apt-get install qemu-system-x86" >&2
	exit 4
}

mkdir -p "$OUT" || exit 3
LOG="$OUT/$EDITION${TAG:+-$TAG}-serial.log"
MON="$OUT/$EDITION${TAG:+-$TAG}.mon"
: > "$LOG"

# Talk to qemu's monitor: this is how the boot menu gets its Enter, how the
# language question is answered, and how the screen gets photographed.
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

# Click at a point in the 1280x800 frame. The guest mouse is relative, so the
# pointer is pushed into the top-left corner first (a big negative move clamps
# there) and then stepped onto the target.
click_at() {
	local x="$1" y="$2"
	mon "mouse_move -3000 -3000"
	sleep 1
	mon "mouse_move $x $y"
	sleep 1
	mon "mouse_button 1"
	sleep 1
	mon "mouse_button 0"
	sleep 1
}

# Give the browser window the keyboard focus without touching the page: the
# window title bar is at a fixed height whatever the page looks like.
focus_window() {
	click_at 640 48
}

# Answer the language question the way a person would: the dialog takes 1 for
# English and 2 for Arabic, and also accepts a click on either button.
choose_language() {
	local code="$1" key
	case "$code" in
		en) key=1 ;;
		ar) key=2 ;;
		*) return 0 ;;
	esac
	echo "== answering the language question: $code (key $key)"
	mon "sendkey $key"
	sleep 3
}

# The panel password is generated at first boot and printed to the journal, and
# nothing stores it: a known default credential in a compliance product would be
# the first thing a reviewer flags. So it is read out of the guest's own console.
panel_password() {
	grep -oE 'generated admin password for [^:]+: [^ ]+' "$LOG" 2>/dev/null | tail -1 | awk '{print $NF}'
}

ask_guest_to_print_password() {
	mon "sendkey ctrl-alt-t"
	sleep 3
	send_text "sudo sh -c \"journalctl -b|grep -m1 'generated admin password'>/dev/ttyS0\""
	mon "sendkey ret"
	sleep 5
}

# «درع»: the panel carries its own login form, and the username field has the
# caret already, so the password goes into the page once the window has focus.
shield_login() {
	local pass=""
	pass=$(panel_password)
	if [ -z "$pass" ]; then
		echo "== password is not on the console; asking the guest to print it there"
		ask_guest_to_print_password
		pass=$(panel_password)
	fi
	if [ -z "$pass" ]; then
		echo "== could not read the admin password; the panel will stay at its prompt"
		return 1
	fi
	echo "== signing in to the shield panel"
	focus_window
	send_text "admin"
	sleep 1
	mon "sendkey tab"
	sleep 1
	send_text "$pass"
	sleep 1
	mon "sendkey ret"
	sleep 8
	return 0
}

# «معمل»: labhub asks through the browser's own credential dialog, which is a
# separate window with the caret in the username field.
lab_login() {
	local pass=""
	pass=$(panel_password)
	if [ -z "$pass" ]; then
		echo "== password is not on the console; asking the guest to print it there"
		ask_guest_to_print_password
		pass=$(panel_password)
	fi
	if [ -z "$pass" ]; then
		echo "== could not read the labhub admin password; the panel stays at its prompt"
		return 1
	fi
	echo "== signing in to the lab panel"
	click_at 640 234
	send_text "admin"
	sleep 1
	mon "sendkey tab"
	sleep 1
	send_text "$pass"
	sleep 1
	mon "sendkey ret"
	sleep 8
	return 0
}

rm -f "$MON"
echo "== booting $(basename "$ISO") for $EDITION with ${MEMORY} MB RAM (language: ${LANG_PICK:-default})"
qemu-system-x86_64 \
	-machine "pc,accel=kvm:tcg" \
	-smp "$CPUS" -m "$MEMORY" \
	-cdrom "$ISO" -boot "order=d,menu=off" \
	-vnc 127.0.0.1:9 -vga "$VGA" \
	-serial "file:$LOG" \
	-monitor "unix:$MON,server,nowait" \
	-netdev user,id=net0 -device e1000,netdev=net0 \
	-no-reboot >> "$OUT/$EDITION${TAG:+-$TAG}-qemu.log" 2>&1 &
pid=$!

# Wait for a line to appear in the guest's own console output. Everything below
# is driven by what the guest says, not by a fixed clock: the first version sent
# its keystrokes on a schedule and they landed on the boot menu, so the language
# question was never answered and the frames showed a login screen.
wait_for() {
	local pattern="$1" limit="$2" i=0
	while [ "$i" -lt "$limit" ]; do
		grep -qE "$pattern" "$LOG" 2>/dev/null && return 0
		kill -0 "$pid" 2>/dev/null || return 1
		sleep 1
		i=$((i + 1))
	done
	return 1
}

echo "== waiting for the boot menu"
if wait_for 'Press \[Tab\]|boot:|Loading' 150; then
	sleep 2
	for _ in 1 2 3; do mon "sendkey ret"; sleep 3; done
else
	echo "== no boot menu line seen; carrying on"
fi
shot "boot"

echo "== waiting for the system language question"
if wait_for 'LABSHIELD-LANGUAGE-ASK system' 240; then
	sleep 3
	shot "question-system"
	choose_language "${SYS_PICK:-ar}"
	sleep 3
else
	echo "== the system language question never appeared"
	shot "no-question-system"
fi

echo "== waiting for the program language question"
if wait_for 'LABSHIELD-LANGUAGE-ASK program' 60; then
	sleep 3
	shot "question-program"
else
	# The second question does not always announce itself on the serial line -
	# by then a getty owns ttyS0 on the faster images - but the question itself
	# follows the first answer within a second, so the answer is sent anyway.
	# What confirms it is the chooser's own record line, read just below.
	echo "== the program language question did not announce itself; answering it anyway"
	shot "question-program-unseen"
fi
choose_language "${PROG_PICK:-ar}"
sleep 4
shot "chosen"

# The chooser prints one line naming both answers it wrote. That line, not the
# keystroke, is the evidence that the two settings were set independently.
PROOF="$OUT/$EDITION${TAG:+-$TAG}-proof.txt"
if wait_for 'LABSHIELD-LANGUAGE: system=' 120; then
	recorded=$(grep -h 'LABSHIELD-LANGUAGE: system=' "$LOG" | tail -1)
	echo "== the chooser recorded: $recorded"
	printf '%s\n' "$recorded" > "$PROOF"
	case "$recorded" in
		*"system=${SYS_PICK:-ar} program=${PROG_PICK:-ar}"*)
			echo "== both answers were recorded as asked" ;;
		*)
			echo "LABSHIELD-PROOF-MISSING: the recorded answers are not the ones asked for" >&2 ;;
	esac
else
	echo "LABSHIELD-PROOF-MISSING: the chooser never printed its record of the two answers" >&2
	printf 'LABSHIELD-PROOF-MISSING: no record line\n' > "$PROOF"
fi

echo "== waiting for the session to start"
if wait_for 'LABSHIELD-SESSION:' 180; then
	echo "== the session reported its language: $(grep -h 'LABSHIELD-SESSION:' "$LOG" | tail -1)"
else
	echo "== the session never reported a language"
fi

# The session bus, the panel and the browser need a moment to paint.
sleep 35
shot "t-desktop"
sleep 25
shot "t-desktop2"

# Sign in to the panel so the frame shows the panel, not its password prompt.
if [ "$EDITION" = "shield" ]; then
	shield_login
else
	lab_login
fi
sleep 12
shot "t-panel"
sleep 25
shot "final"

kill "$pid" 2>/dev/null || true
wait "$pid" 2>/dev/null || true

echo "== frames for $EDITION${TAG:+ $TAG}:"
ls -l "$OUT/$EDITION${TAG:+-$TAG}"-*.ppm 2>/dev/null || echo "   none"

# The session writes its own language to the console. That line, not the picture,
# is what proves which language the desktop actually came up in.
echo "== what the guest said about the language and the display (${EDITION}${TAG:+ $TAG}):"
grep -inE 'LABSHIELD-SESSION|LABSHIELD-SELFTEST:' "$LOG" 2>/dev/null | tail -5 || echo "   no session line"
grep -inE 'lightdm|xfce|Xorg|\(EE\)|\(WW\)|greeter|display-manager|drm|fb0|modeset' "$LOG" 2>/dev/null | tail -20 || echo "   nothing in the serial log mentions the display"
exit 0
