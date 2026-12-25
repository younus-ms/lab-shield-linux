#!/bin/bash
# Build an ISO for one edition.
#
# Everything it needs is in this repository: the shared base in
# base/live-build/, the edition overlay in editions/<edition>/live-build/, and
# the Python apps in apps/. It runs live-build in a scratch directory, so the
# repository itself stays clean.
#
#   sudo base/tools/build.sh --edition lab --out dist
#   sudo base/tools/build.sh --edition shield --out dist --acceptance
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
EDITION=""
OUT="$REPO/dist"
ACCEPTANCE=0
SKIP_VERIFY=0
MEMORY=2048
VERSION="$(cat "$REPO/VERSION")"

usage() {
	sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'
	echo "options: --edition lab|shield  --out DIR  --acceptance  --skip-verify  --memory MB"
}

while [ $# -gt 0 ]; do
	case "$1" in
		--edition) EDITION="$2"; shift 2 ;;
		--out) OUT="$2"; shift 2 ;;
		--acceptance) ACCEPTANCE=1; shift ;;
		--skip-verify) SKIP_VERIFY=1; shift ;;
		--memory) MEMORY="$2"; shift 2 ;;
		-h|--help) usage; exit 0 ;;
		*) echo "unknown option: $1" >&2; usage; exit 2 ;;
	esac
done

case "$EDITION" in
	lab|shield) ;;
	*) echo "--edition must be lab or shield" >&2; exit 2 ;;
esac

if [ "$(id -u)" -ne 0 ]; then
	echo "this needs root: live-build creates a chroot and loop devices" >&2
	echo "run it as: sudo $0 --edition $EDITION" >&2
	exit 3
fi

for tool in lb debootstrap xorriso mksquashfs; do
	command -v "$tool" >/dev/null 2>&1 || {
		echo "missing build tool: $tool" >&2
		echo "install with: apt-get install live-build debootstrap squashfs-tools xorriso" >&2
		exit 4
	}
done

# make every output path absolute: the build runs after a cd into the work tree
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"

echo "== edition $EDITION, version $VERSION"
WORK="$REPO/build/$EDITION"
# keep live-build's package cache between runs: it is the slowest part
if [ -d "$WORK/cache" ]; then
	mkdir -p "$REPO/build/.cache-$EDITION"
	rm -rf "$REPO/build/.cache-$EDITION"
	mv "$WORK/cache" "$REPO/build/.cache-$EDITION"
fi
rm -rf "$WORK"
mkdir -p "$WORK" "$OUT"
if [ -d "$REPO/build/.cache-$EDITION" ]; then
	mv "$REPO/build/.cache-$EDITION" "$WORK/cache"
fi

echo "== assemble the tree (shared base, then the edition overlay)"
cp -a "$REPO/base/live-build/." "$WORK/"
cp -a "$REPO/editions/$EDITION/live-build/." "$WORK/"

# The live self-test is a file plus an init script and a systemd unit. Git
# carries neither the executable bit nor the symlinks that enable it, so set
# both here, before live-build copies the chroot.
SELFTEST="$WORK/config/includes.chroot/usr/local/sbin/labshield-selftest"
INITD="$WORK/config/includes.chroot/etc/init.d/labshield-selftest"
chmod 0755 "$SELFTEST" "$INITD" 2>/dev/null || true
mkdir -p "$WORK/config/includes.chroot/etc/rc2.d" \
	"$WORK/config/includes.chroot/etc/systemd/system/multi-user.target.wants"
ln -sf ../init.d/labshield-selftest \
	"$WORK/config/includes.chroot/etc/rc2.d/S99labshield-selftest"
ln -sf ../labshield-selftest.service \
	"$WORK/config/includes.chroot/etc/systemd/system/multi-user.target.wants/labshield-selftest.service"

echo "== installer configuration into the image"
mkdir -p "$WORK/config/includes.chroot/etc/calamares"
cp -a "$WORK/calamares/." "$WORK/config/includes.chroot/etc/calamares/"

echo "== applications into the image"
APPS="$WORK/config/includes.chroot/usr/lib"
mkdir -p "$APPS/arabic-tools" "$APPS/labhub" "$APPS/shield"
cp "$REPO/apps/arabic_tools/"*.py "$REPO/apps/arabic_tools/hijri_table.json" "$APPS/arabic-tools/"
if [ "$EDITION" = "lab" ]; then
	cp "$REPO/apps/labhub/"*.py "$APPS/labhub/"
	mkdir -p "$APPS/labhub/ui" "$APPS/labhub/units"
	cp "$REPO/apps/labhub/ui/"* "$APPS/labhub/ui/"
	cp "$REPO/apps/labhub/units/"* "$APPS/labhub/units/"
	cp "$REPO/base/tools/mirror-build.py" "$APPS/labhub/mirror-build.py"
	mkdir -p "$WORK/config/includes.chroot/usr/share/labshield"
	cat "$WORK/config/package-lists/"*.list.chroot | grep -v '^#' | awk 'NF{print $1}' | sort -u \
		> "$WORK/config/includes.chroot/usr/share/labshield/mirror-packages.txt"
fi
if [ "$EDITION" = "shield" ]; then
	cp "$REPO/apps/shield_admin/checks.py" "$REPO/apps/shield_admin/shield_admin.py" "$APPS/shield/"
	mkdir -p "$APPS/shield/ui" "$APPS/shield/units"
	cp "$REPO/apps/shield_admin/ui/"* "$APPS/shield/ui/"
	cp "$REPO/apps/shield_admin/units/"* "$APPS/shield/units/"
	cp "$REPO/apps/audit_export/audit_export.py" "$APPS/shield/"
fi

if [ "$SKIP_VERIFY" -eq 0 ]; then
	echo "== verify every package name against the live Debian archive"
	python3 "$REPO/base/tools/verify-packages.py" --suite bookworm \
		$(for f in "$WORK/config/package-lists/"*.list.chroot; do echo --list "$f"; done)
fi

echo "== make the chroot hooks visible to this build host's live-build"
# Debian's live-build reads config/hooks/normal/*.hook.chroot. The live-build on
# the GitHub runner is Ubuntu's 3.0~a57, which only reads config/hooks/*.chroot at
# the top level and silently ignores normal/. Without this copy it prints "Begin
# executing hooks..." and runs nothing, which is what every image before today
# did: no Arabic defaults, no labhub unit, no nginx site, no Shield hardening.
# Debian's live-build ignores top-level hooks, so nothing runs twice.
for hook in "$WORK"/config/hooks/normal/*.hook.chroot; do
	[ -e "$hook" ] || continue
	cp -f "$hook" "$WORK/config/hooks/$(basename "$hook")"
	echo "ok: $(basename "$hook") is visible to both hook layouts"
done

echo "== live-build"
cd "$WORK"
export EDITION VERSION EDITION_LABEL="labshield-$EDITION"
export DEBIAN_FRONTEND=noninteractive
sh auto/config
# live-build's hybrid step needs isohybrid (package syslinux-utils). The CI
# image installs it, but a bare build host may not have it, so check here too.
if ! command -v isohybrid >/dev/null 2>&1; then
	echo "== isohybrid missing, installing syslinux-utils"
	apt-get install -y --no-install-recommends syslinux-utils || echo "WARNING: could not install syslinux-utils" >&2
fi
command -v isohybrid >/dev/null 2>&1 && echo "ok: isohybrid at $(command -v isohybrid)" || echo "WARNING: isohybrid still missing"

echo "== resources before the build"
df -h / /tmp | tail -2
free -m | head -2

# keep the whole log in a file, and print the tail plus the resource state if it
# fails, so the CI step shows the real reason instead of a bare exit code
if ! lb build > "$OUT/build-$EDITION.log" 2>&1; then
	# print the last lines first: the CI log view only shows the top of a step
	echo "== BUILD FAILED: last 14 lines"
	tail -14 "$OUT/build-$EDITION.log"
	echo "== BUILD FAILED: error digest"
	grep -nE "^(E|W): |^E: |dpkg: error|^Error|Error:|Traceback|hook|FAILED|No space left" \
		"$OUT/build-$EDITION.log" | grep -v "policy-rc.d denied" | tail -12 || true
	echo "== resources"
	df -h / | tail -1
	# a late cosmetic step (isohybrid, md5) can fail after the ISO exists:
	# keep the image rather than throwing away a good build
	if ls "$WORK"/*.iso >/dev/null 2>&1; then
		echo "WARNING: lb build failed but an ISO exists; continuing with it"
	else
		exit 5
	fi
fi
tail -5 "$OUT/build-$EDITION.log"
echo "== live-build stages in the log"
grep -nE "^\[.*\] lb_(config|bootstrap|chroot|binary|source)" "$OUT/build-$EDITION.log" || true
grep -cE "^P: Begin" "$OUT/build-$EDITION.log" | sed "s/^/P: Begin lines: /"

ISO=$(ls -1 "$WORK"/*.iso 2>/dev/null | head -1)
if [ -z "$ISO" ]; then
	echo "build finished without an ISO; see $OUT/build-$EDITION.log" >&2
	exit 5
fi

STAMP=$(date -u +%Y%m%d)
TARGET="$OUT/lab-shield-$EDITION-$VERSION-$STAMP-amd64.iso"
cp "$ISO" "$TARGET"

# live-build is not installing a bootloader on this runner: the image it
# produces holds /live/* only, with no isolinux and no El Torito record, so it
# cannot boot. Install isolinux here and build the image explicitly. This is a
# workaround for the build host, not a preference: it only runs when the image
# live-build produced has no boot record.
# an image is bootable only when it carries a real El Torito boot image, not
# just the words "El Torito" somewhere in xorriso's notes
has_boot_record() {
	local out
	out=$(xorriso -indev "$1" -report_el_torito plain 2>/dev/null || true)
	case "$out" in
		*"El Torito img path"*) return 0 ;;
		*) return 1 ;;
	esac
}

BINDIR="$WORK/binary"
REBUILT=0
if ! has_boot_record "$TARGET"; then
	echo "== live-build's image has no boot record; building the image here instead"
	echo "== bootloader settings live-build recorded:"
	grep -iE "bootloader|bootappend" "$WORK/config/binary" 2>/dev/null || echo "(none)"
	ISOBOOT="isolinux/isolinux.bin"
	BOOTDIR="$BINDIR/isolinux"
	mkdir -p "$BOOTDIR"
	if [ -f /usr/lib/ISOLINUX/isolinux.bin ]; then
		cp -f /usr/lib/ISOLINUX/isolinux.bin "$BOOTDIR/"
	else
		echo "WARNING: /usr/lib/ISOLINUX/isolinux.bin is missing; install the isolinux package" >&2
	fi
	cp -f /usr/lib/syslinux/modules/bios/*.c32 "$BOOTDIR/" 2>/dev/null || true
	# isolinux cannot follow the symlinks live-build leaves in /live, so give it
	# real files under the names the boot menu uses
	echo "== /live before naming the kernel:"
	ls -l "$BINDIR/live" | head -12
	KV=$(ls "$BINDIR/live/vmlinuz-"* 2>/dev/null | head -1)
	KI=$(ls "$BINDIR/live/initrd.img-"* 2>/dev/null | head -1)
	if [ -n "$KV" ] && [ -n "$KI" ]; then
		rm -f "$BINDIR/live/vmlinuz" "$BINDIR/live/initrd.img"
		cp -fL "$KV" "$BINDIR/live/vmlinuz"
		cp -fL "$KI" "$BINDIR/live/initrd.img"
		echo "ok: /live/vmlinuz and /live/initrd.img are real files now"
	else
		echo "WARNING: no versioned kernel or initrd found in $BINDIR/live" >&2
	fi
	[ -f /usr/lib/syslinux/modules/bios/ldlinux.c32 ] || echo "WARNING: no c32 modules copied" >&2
	cat > "$BOOTDIR/isolinux.cfg" <<EOF
serial 0 115200
console 0
ui menu.c32
menu title Lab and Shield Linux - ${EDITION_LABEL} ${VERSION}
menu color title 1;37;44 #c0ffffff #00000000 std
prompt 0
timeout 50
default live

label live
	menu label ^Start ${EDITION_LABEL} ${VERSION}
	kernel /live/vmlinuz
	append initrd=/live/initrd.img boot=live components quiet console=tty0 console=ttyS0,115200n8 username=lab hostname=lab locale=ar_EG.UTF-8 locales=ar_EG.UTF-8 keyboard-layouts=ara,us utc=no labshield.edition=${EDITION} labshield.selftest=1

label live-safe
	menu label ^Safe mode (no kernel mode setting)
	kernel /live/vmlinuz
	append initrd=/live/initrd.img boot=live components quiet console=tty0 console=ttyS0,115200n8 username=lab hostname=lab nomodeset xforcevesa locale=ar_EG.UTF-8 locales=ar_EG.UTF-8 keyboard-layouts=ara,us utc=no labshield.edition=${EDITION} labshield.selftest=1
EOF
	# live-build's binary stage also skipped the live hooks, so put them where
	# live-boot looks for them (/lib/live/config on the image)
	if compgen -G "$WORK/config/hooks/live/*.hook.live" >/dev/null; then
		mkdir -p "$BINDIR/lib/live/config"
		for h in "$WORK"/config/hooks/live/*.hook.live; do
			name=$(basename "$h" .hook.live)
			install -m 0755 "$h" "$BINDIR/lib/live/config/$name"
			echo "  live hook: $name"
		done
	else
		echo "WARNING: no live hooks found in $WORK/config/hooks/live" >&2
	fi
	echo "== isolinux.cfg written:"
	cat "$BOOTDIR/isolinux.cfg"
	MBR=""
	for c in /usr/lib/ISOLINUX/isohdpfx.bin /usr/lib/syslinux/mbr/isohdpfx.bin; do
		[ -f "$c" ] && MBR="$c" && break
	done
	echo "== isohybrid MBR: ${MBR:-none}"
	if xorriso -as mkisofs -r -J -joliet-long -l \
			${MBR:+-isohybrid-mbr "$MBR"} \
			-V "$(echo "$EDITION_LABEL" | tr '[:lower:]' '[:upper:]')" \
			-b "$ISOBOOT" -c isolinux/boot.cat -no-emul-boot \
			-boot-load-size 4 -boot-info-table \
			-o "$TARGET.rebuilt" "$BINDIR" > "$OUT/rebuild-$EDITION.log" 2>&1; then
		mv "$TARGET.rebuilt" "$TARGET"
		REBUILT=1
		echo "ok: built the image with isolinux and an El Torito boot record"
	else
		echo "WARNING: the rebuild failed; see $OUT/rebuild-$EDITION.log" >&2
		tail -20 "$OUT/rebuild-$EDITION.log" >&2 || true
		rm -f "$TARGET.rebuilt"
	fi
fi

# The live ISO ships its boot menu with "timeout 0": it waits for someone to
# press Enter, which is right for a person and wrong for an unattended install
# and for the automated boot test. Rewrite the menu so it boots the default
# entry after five seconds, and keep the original in the log.
TMPD=$(mktemp -d)
for cfg in /isolinux/isolinux.cfg /boot/isolinux/isolinux.cfg; do
	[ "$REBUILT" -eq 1 ] && break
	if xorriso -osirrox on -indev "$TARGET" -extract "$cfg" "$TMPD/isolinux.cfg" >/dev/null 2>&1; then
		echo "== $cfg in the image:"
		cat "$TMPD/isolinux.cfg"
		if grep -qE '^timeout' "$TMPD/isolinux.cfg"; then
			sed -i 's/^timeout.*/timeout 50/' "$TMPD/isolinux.cfg"
		else
			echo "timeout 50" >> "$TMPD/isolinux.cfg"
		fi
		if xorriso -indev "$TARGET" -outdev "$TARGET.patched" -boot_image any keep \
				-map "$TMPD/isolinux.cfg" "$cfg" > "$OUT/patch-$EDITION.log" 2>&1; then
			mv "$TARGET.patched" "$TARGET"
			echo "ok: the boot menu now auto-boots after 5 seconds"
		else
			echo "WARNING: could not patch the boot menu; see $OUT/patch-$EDITION.log" >&2
			rm -f "$TARGET.patched"
		fi
		break
	fi
done
rm -rf "$TMPD"

# Make the image bootable from a USB stick as well as from a CD or a VM.
# live-build's own hybrid step calls isohybrid from inside its binary stage,
# which fails on this runner ("isohybrid: not found"), so the plain ISO is
# built first and hybridised here, on the host, where the tool is present.
if command -v isohybrid >/dev/null 2>&1; then
	if isohybrid "$TARGET" >/dev/null 2>&1; then
		echo "ok: ISO is hybrid (USB bootable)"
	else
		echo "WARNING: isohybrid failed; the ISO still boots from CD/VM but not USB" >&2
	fi
else
	echo "WARNING: isohybrid not available; ISO is not USB bootable" >&2
fi
(cd "$OUT" && sha256sum "$(basename "$TARGET")" > "$(basename "$TARGET").sha256")

echo "== what is inside the image's filesystem"
SQUASHFS=$(ls "$WORK"/binary/live/filesystem.squashfs 2>/dev/null | head -1)
if [ -n "$SQUASHFS" ] && command -v unsquashfs >/dev/null 2>&1; then
	# No head limit here: this file is what the check below reads, and cutting it
	# short once hid a real file behind newer ones that sort earlier, which
	# failed a build whose image was fine.
	unsquashfs -l "$SQUASHFS" 2>/dev/null | grep -E "labshield|/etc/rc2\.d/S99|calamares$" \
		| tee "$OUT/inside-$EDITION.txt"
	MISSING=0
	for want in /usr/local/sbin/labshield-selftest /etc/init.d/labshield-selftest \
			/etc/rc2.d/S99labshield-selftest /etc/systemd/system/labshield-selftest.service; do
		if grep -qx "squashfs-root$want" "$OUT/inside-$EDITION.txt" 2>/dev/null || \
			grep -q "$want$" "$OUT/inside-$EDITION.txt" 2>/dev/null; then
			echo "  present: $want"
		else
			echo "  MISSING from the image: $want" >&2
			MISSING=1
		fi
	done
	if [ "$MISSING" -eq 1 ]; then
		echo "== BUILD FAILED: the self-test is not inside the image, so it can never run" >&2
		echo "== everything matching labshield or calamares in the image:" >&2
		head -60 "$OUT/inside-$EDITION.txt" >&2 || true
		exit 7
	fi
else
	echo "WARNING: cannot list the image filesystem (unsquashfs or squashfs missing)" >&2
fi

echo "== structural checks on the ISO"
{
	echo "--- top of the image ---"
	xorriso -indev "$TARGET" -find / -exec lsdl 2>&1 | head -25
	echo "--- El Torito ---"
	xorriso -indev "$TARGET" -report_el_torito plain 2>&1 | head -30
	echo "--- live filesystem ---"
	xorriso -indev "$TARGET" -find / -name "filesystem.squashfs" -exec lsdl 2>&1 | head -5
} | tee "$OUT/structure-$EDITION.txt"
if ! has_boot_record "$TARGET"; then
	echo "== BUILD FAILED: the ISO has no boot record, so it cannot boot" >&2
	echo "== last 60 lines of the live-build log" >&2
	tail -60 "$OUT/build-$EDITION.log" >&2
	exit 6
fi

python3 - "$TARGET" "$EDITION" "$VERSION" "$OUT" <<'INFO'
import hashlib, json, os, sys
iso, edition, version, out = sys.argv[1:5]
digest = hashlib.sha256()
with open(iso, "rb") as handle:
    for chunk in iter(lambda: handle.read(1 << 20), b""):
        digest.update(chunk)
info = {"edition": edition, "version": version, "iso": os.path.basename(iso),
        "size_bytes": os.path.getsize(iso), "sha256": digest.hexdigest(),
        "base": "debian-bookworm"}
path = os.path.join(out, "build-info-%s.json" % edition)
with open(path, "w") as handle:
    json.dump(info, handle, indent=1)
print(json.dumps(info, indent=1))
INFO

if [ "$ACCEPTANCE" -eq 1 ]; then
	echo "== boot test"
	"$REPO/base/tools/acceptance-qemu.sh" --iso "$TARGET" --edition "$EDITION" \
		--log "$OUT/boot-$EDITION.log" --memory "$MEMORY" --report "$OUT/acceptance-$EDITION.json"
fi

echo "== done: $TARGET"


