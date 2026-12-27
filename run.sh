#!/usr/bin/env bash
# run.sh — run the parts of this project that need no root, on any Linux with Python 3.
#
#   ./run.sh demo     start the «معمل» (Lab) and «درع» (Shield) panels locally
#   ./run.sh lab      start the «معمل» panel only
#   ./run.sh shield   start the «درع» panel only
#   ./run.sh test     run every local test (no root, no network)
#   ./run.sh help     this text
#
# Everything listens on 127.0.0.1 only. Data goes to /tmp/labshield-demo.
# Override with LABSHIELD_DEMO_DIR, LABSHIELD_DEMO_PASSWORD, LABHUB_PORT,
# SHIELD_PORT, PYTHON.
#
# The panels are the two applications of the project. Building the ISO itself
# needs root and live-build; that path is in docs/BUILD.en.md and
# docs/BUILD.ar.md.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PYTHON:-python3}"
DEMO_DIR="${LABSHIELD_DEMO_DIR:-/tmp/labshield-demo}"
ADMIN_USER="${LABSHIELD_ADMIN_USER:-admin}"
PASSWORD="${LABSHIELD_DEMO_PASSWORD:-labshield-demo}"
LAB_PORT="${LABHUB_PORT:-8099}"
SHIELD_PORT="${SHIELD_PORT:-8100}"
LAB_SERVER="$ROOT/apps/labhub/labhub_server.py"
SHIELD_SERVER="$ROOT/apps/shield_admin/shield_admin.py"

PIDS=()

usage() {
	awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "${BASH_SOURCE[0]}"
}

die() {
	printf 'run.sh: %s\n' "$1" >&2
	exit 1
}

cleanup() {
	local pid
	for pid in "${PIDS[@]:-}"; do
		[ -n "$pid" ] && kill "$pid" 2>/dev/null || true
	done
}

check_python() {
	command -v "$PY" >/dev/null 2>&1 || die "python3 not found; install python3 or set PYTHON"
	"$PY" - <<'EOF' >/dev/null || die "this needs Python 3.7 or newer"
import sys
raise SystemExit(0 if sys.version_info >= (3, 7) else 1)
EOF
	[ -f "$LAB_SERVER" ] || die "run this from a clone of the repository ($LAB_SERVER is missing)"
	[ -f "$SHIELD_SERVER" ] || die "run this from a clone of the repository ($SHIELD_SERVER is missing)"
}

port_busy() {
	"$PY" - "$1" <<'EOF'
import socket, sys
s = socket.socket()
s.settimeout(0.5)
try:
    s.connect(("127.0.0.1", int(sys.argv[1])))
except OSError:
    raise SystemExit(1)
finally:
    s.close()
raise SystemExit(0)
EOF
}

banner() {
	printf '\n  %s\n' "$1"
	printf '  user %s · password %s · data %s\n\n' "$ADMIN_USER" "$PASSWORD" "$DEMO_DIR"
}

start_lab() {
	local data="$DEMO_DIR/labhub"
	mkdir -p "$data"
	port_busy "$LAB_PORT" && die "port $LAB_PORT is busy; set LABHUB_PORT to another one"
	"$PY" "$LAB_SERVER" --data "$data" --set-password "$PASSWORD" >/dev/null
	"$PY" "$LAB_SERVER" --listen 127.0.0.1 --port "$LAB_PORT" --data "$data" &
	PIDS+=("$!")
	printf '  «معمل» Lab     http://127.0.0.1:%s\n' "$LAB_PORT"
}

start_shield() {
	local data="$DEMO_DIR/shield"
	mkdir -p "$data"
	port_busy "$SHIELD_PORT" && die "port $SHIELD_PORT is busy; set SHIELD_PORT to another one"
	"$PY" "$SHIELD_SERVER" --data "$data" --set-password "$PASSWORD" >/dev/null
	"$PY" "$SHIELD_SERVER" --listen 127.0.0.1 --port "$SHIELD_PORT" --data "$data" --root / &
	PIDS+=("$!")
	printf '  «درع» Shield   http://127.0.0.1:%s\n' "$SHIELD_PORT"
	printf '                 (the checks read this machine: --root /)\n'
}

run_tests() {
	cd "$ROOT"
	sh tests/run-all.sh
}

main() {
	local action="${1:-help}"
	check_python
	trap cleanup EXIT INT TERM
	case "$action" in
	demo)
		banner "starting both panels"
		start_lab
		start_shield
		printf '\n  Ctrl-C stops both.\n'
		wait
		;;
	lab)
		banner "starting the «معمل» panel"
		start_lab
		printf '\n  Ctrl-C stops it.\n'
		wait
		;;
	shield)
		banner "starting the «درع» panel"
		start_shield
		printf '\n  Ctrl-C stops it.\n'
		wait
		;;
	test)
		run_tests
		;;
	help | -h | --help)
		usage
		;;
	*)
		usage
		die "unknown action: $action"
		;;
	esac
}

main "$@"
