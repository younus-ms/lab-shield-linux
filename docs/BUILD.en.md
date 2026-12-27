# Building «معمل» and «درع» from scratch

This guide takes a Debian or Ubuntu machine with nothing installed and ends with
two bootable ISO files, each tested in QEMU, each with a checksum. It names every
command and every file path. The Arabic version is `docs/BUILD.ar.md`.

If you only want the short version: install the packages in step 2, then run
`sudo base/tools/build.sh --edition lab --out dist --acceptance`.

---

## 1. What you are building

One repository produces two live images from one shared base:

| Edition | Arabic name | What it is for | Where its differences live |
| --- | --- | --- | --- |
| `lab` | «معمل» | a classroom machine: lab management panel, offline course mirror, teaching software | `editions/lab/live-build/`, `apps/labhub/` |
| `shield` | «درع» | a device under data protection controls: disk encryption, audit, firewall, compliance panel | `editions/shield/live-build/`, `apps/shield_admin/`, `apps/audit_export/` |

Everything else is shared and lives in `base/`. A live image means the machine
boots from the ISO and runs in RAM, with an optional installer (Calamares) on
the desktop.

The ISO asks two language questions before the desktop starts. They are
independent, and section 8 explains exactly where each answer is written.

---

## 2. What you need

**Host.** Debian 12 (bookworm) or Ubuntu 24.04, `amd64`. Debian 12 is what the
images are built on; Ubuntu is what the CI runner uses, so both are known to
work.

**Access.** Root. live-build creates a chroot, loop devices and mounts. There is
no unprivileged mode.

**Disk.** 12 GB free under the repository and under `/tmp`. The first build
downloads several hundred packages; later builds reuse `build/<edition>/cache`.

**Network.** Needed for the first build and whenever the package cache is cold.

**Packages.** This is the exact list the CI installs:

```sh
sudo apt-get update
sudo apt-get install -y --no-install-recommends \
  live-build debootstrap squashfs-tools xorriso \
  isolinux syslinux-common syslinux-efi syslinux-utils grub-efi-amd64-bin grub-pc-bin \
  mtools dosfstools qemu-system-x86 ovmf python3-yaml debian-archive-keyring
```

What each group is for:

| Package | Why it is needed |
| --- | --- |
| `live-build debootstrap` | the ISO builder itself |
| `squashfs-tools` | `mksquashfs` builds the image filesystem, `unsquashfs` inspects it |
| `xorriso` | writes the ISO, and rebuilds it when the boot record is missing |
| `isolinux syslinux-common syslinux-utils` | bootloader files and `isohybrid` (USB bootable) |
| `grub-efi-amd64-bin grub-pc-bin` | EFI boot on the same image |
| `mtools dosfstools` | EFI partition handling |
| `qemu-system-x86` | the boot test and the screenshots |
| `ovmf` | EFI firmware for QEMU |
| `python3-yaml` | `tests/check_yaml.py` and the package verifier |

Python 3 is already on the host; the build scripts use it directly.

---

## 3. Get the code

```sh
git clone https://github.com/younus-ms/lab-shield-linux.git
cd lab-shield-linux
```

The repository is public, so the clone above needs no account. To push changes you
need write access to it and a token or an SSH key configured for that account.

---

## 4. How the repository is laid out

| Path | What it is |
| --- | --- |
| `VERSION` | the version stamped into every ISO filename |
| `Makefile` | convenience targets: verify, lint, test, build-lab, build-shield, clean |
| `base/live-build/` | the shared live-build tree (both editions) |
| `base/live-build/auto/config` | the single file that decides the ISO's shape |
| `base/live-build/config/package-lists/*.list.chroot` | packages shared by both editions |
| `base/live-build/config/hooks/normal/*.hook.chroot` | chroot hooks, run in name order |
| `base/live-build/config/hooks/live/*.hook.live` | hooks that run in the live session |
| `base/live-build/config/includes.chroot/` | files copied straight into the image |
| `base/live-build/calamares/` | the graphical installer's configuration |
| `base/tools/build.sh` | the build driver (this is what you run) |
| `base/tools/acceptance-qemu.sh` | boots an ISO and checks what the guest reports |
| `base/tools/capture-shots.sh` | boots an ISO with a display and photographs it |
| `base/tools/verify-packages.py` | checks every package name against the Debian archive |
| `editions/lab/live-build/` | «معمل» overlay: its package list, edition marker, Calamares |
| `editions/shield/live-build/` | «درع» overlay: same shape |
| `apps/labhub/` | the lab management server and its web page |
| `apps/shield_admin/` | the shield control panel, its checks and its web page |
| `apps/audit_export/` | the audit bundle exporter |
| `apps/arabic_tools/` | Hijri date and Arabic text helpers |
| `tests/` | unit tests, the end to end lab test, the YAML check |
| `docs/` | this guide and the rest of the documentation |
| `.github/workflows/build.yml` | the CI build, audit, boot test and screenshot run |

The build never writes into the repository except `build/` (scratch, cache) and
`dist/` (outputs). `make clean` removes both.

---

## 5. How live-build is configured

There is one configuration file, `base/live-build/auto/config`. It is shared on
purpose, so a fix lands in both editions. The edition is passed in as an
environment variable by `base/tools/build.sh`.

The settings that matter:

| Flag | Value here | Why |
| --- | --- | --- |
| `--mode debian` | `debian` | plain live-build, no Ubuntu-specific paths |
| `--distribution` | `bookworm` | Debian 12 |
| `--archive-areas` | `main non-free-firmware` | firmware without `contrib` |
| `--security false` | off | the live image is rebuilt, not patched in place |
| `--binary-images` | `iso` | one hybrid ISO, CD and USB |
| `--bootloader` | `syslinux,grub-efi` | BIOS and EFI from the same file |
| `--apt-recommends false` | off | keeps the image near 1.2 GB instead of 2 GB |
| `--bootappend-live` | `console=tty0 console=ttyS0,115200n8 locale=ar_EG.UTF-8 keyboard-layouts=us,ara keyboard-options=grp:alt_shift_toggle` | serial console for the tests, Arabic locale by default, Latin keyboard first with Arabic on Alt+Shift |
| `--cache true --cache-stages "bootstrap rootfs"` | on | the second build is much faster |

`--apt-recommends false` has one consequence worth knowing: `xfce4` does not
pull in an X server, so `xserver-xorg` is named explicitly in
`base/live-build/config/package-lists/desktop.list.chroot`. Without it lightdm
starts and the screen stays black.

The edition overlay is copied over the base before the build:

```sh
cp -a base/live-build/.            build/<edition>/
cp -a editions/<edition>/live-build/. build/<edition>/
```

So anything in `editions/<edition>/live-build/` wins over the same path in
`base/`. That is how the edition marker (`etc/labshield/edition`) and the
edition package list are set.

---

## 6. Build an edition

```sh
sudo base/tools/build.sh --edition lab --out dist
sudo base/tools/build.sh --edition shield --out dist
```

Add `--acceptance` to boot the result in QEMU at the end of the build:

```sh
sudo base/tools/build.sh --edition lab --out dist --acceptance
```

Options:

| Option | Meaning |
| --- | --- |
| `--edition lab\|shield` | which image (required) |
| `--out DIR` | where the ISO and logs go (default `dist`) |
| `--acceptance` | boot the ISO in QEMU after building |
| `--skip-verify` | skip the online package name check (offline builds) |
| `--memory MB` | RAM for the acceptance boot (default 2048) |

`make build-lab` and `make build-shield` do the same thing with `--acceptance`.

A cold build takes 25 to 40 minutes on a modern machine, most of it downloading
and unpacking packages. A warm build with the cache is 10 to 20 minutes.

What `dist/` contains afterwards:

| File | What it is |
| --- | --- |
| `lab-shield-<edition>-<version>-<date>-amd64.iso` | the image |
| `....iso.sha256` | its checksum, written by the build |
| `build-<edition>.log` | the complete live-build log |
| `structure-<edition>.txt` | the ISO's boot record and top level listing |
| `inside-<edition>.txt` | the image filesystem, filtered to the project's own files |
| `build-info-<edition>.json` | size, sha256, version, base |
| `boot-<edition>.log` | the serial console of the test boot |
| `acceptance-<edition>.json` | the parsed result of that boot |
| `rebuild-<edition>.log`, `patch-<edition>.log` | only present when the build had to fix the boot record or the boot menu |

If the build is interrupted, `build/<edition>/` is scratch and safe to delete.

---

## 7. Test the ISO in QEMU

This is the exact command the CI runs:

```sh
./base/tools/acceptance-qemu.sh \
  --iso dist/lab-shield-lab-0.3.1-20261225-amd64.iso \
  --edition lab \
  --log dist/boot-lab.log \
  --report dist/acceptance-lab.json \
  --memory 2048 --timeout 900
```

It boots with `-display none` and reads the serial console. The image runs a
self-test at boot and prints one JSON line, `LABSHIELD-SELFTEST: {...}`, which
the script parses into `acceptance-<edition>.json`.

What a pass looks like:

```
PASS booted
PASS locale ar_EG.UTF-8
PASS labhub active
PASS mirror answers apt
...
```

The same script also proves the guest reached userspace. It tries hardware
acceleration first and falls back to emulation, so it works on a machine without
`/dev/kvm`, just slowly.

The self-test JSON carries the fields worth reading when something is wrong:
`locale`, `locale_file`, `cmdline_locale`, `language_default`,
`language_session`, `program_language_default`, `program_language_session`,
`chooser`, `session_entry`, `whisker_menu`, `panel_config`, `ar_translations`,
`desktop_version`.

---

## 8. The two language questions, and where each answer goes

This is the part people ask about most, so it is written out in full.

**What asks.** `/usr/local/bin/labshield-language-console` runs from
`labshield-language.service`, which is ordered `Before=lightdm.service` and runs
on `/dev/tty1`. So the question is on the console before any desktop exists. It
asks twice: first the system interface, then the programs. Each question waits
25 seconds and then keeps the language the machine already had. Keys `1` and `2`
answer.

**What it writes.** Two independent settings, in two places, read by two
different readers:

| Question | Written to | Read by |
| --- | --- | --- |
| system interface (desktop, panel, menus, dialogs, file manager) | `/etc/default/locale` (`LANG`, `LANGUAGE`), `/etc/labshield/language`, `/run/labshield/language` | PAM hands `LANG` to every program in the session; the desktop and everything it starts |
| programs (the edition's panel page, the applications the session launches) | `/etc/labshield/program-language`, `/run/labshield/program-language`, and `/etc/firefox-esr/policies.json` (`intl.locale.requested`) | `apps/labhub/labhub_server.py` and `apps/shield_admin/shield_admin.py` when they render the page, and Firefox for its own interface |

Neither write touches the other. An English desktop with an Arabic panel is a
supported combination, and so is the reverse.

**How the panel server decides.** `session_language()` in both servers, in this
order:

1. the environment variable `LABSHIELD_LANG` if it is `en` or `ar` (handy for
   testing a page without rebooting),
2. `/run/labshield/program-language`,
3. `/etc/labshield/program-language`,
4. otherwise `en`, so a missing or unknown value gives English, never a mixture.

**Change the default in the image.** The default is written at build time by
`base/live-build/config/hooks/normal/0700-desktop-language.hook.chroot`:

```sh
if [ ! -s /etc/labshield/language ]; then
	printf 'ar\n' > /etc/labshield/language
fi
if [ ! -s /etc/labshield/program-language ]; then
	cp /etc/labshield/language /etc/labshield/program-language
fi
```

To ship a different default, edit that `printf`, or drop a file into
`editions/<edition>/live-build/config/includes.chroot/etc/labshield/program-language`
containing `en` or `ar`. The chooser's fallback reads the same files, so a
default set this way is also what an unanswered question keeps.

**Change it without rebuilding.** The applications menu has a "Language / اللغة"
entry, `/usr/local/bin/labshield-language-switch`. It asks the same two
questions, writes both answers to `/run/labshield/`, to the user's
`~/.config/labshield/` and to `/etc/labshield/`, then restarts the session so
every window comes back in the new language.

**The desktop-side chooser** is `/usr/local/bin/labshield-language`, a small GTK
dialog with `--what system|program`, `--default` and `--print-default`. The
console script and the menu entry both use it, which is why the wording of the
two questions is identical everywhere.

**Keyboard.** Unchanged on purpose: Latin first, Arabic on `Alt+Shift`
(`keyboard-layouts=us,ara keyboard-options=grp:alt_shift_toggle` in
`base/live-build/auto/config`).

---

## 9. Add or remove a package

Packages live in `*.list.chroot` files, one package name per line, comments with
`#`:

| File | Applies to |
| --- | --- |
| `base/live-build/config/package-lists/base.list.chroot` | both editions |
| `base/live-build/config/package-lists/desktop.list.chroot` | both editions |
| `base/live-build/config/package-lists/arabic.list.chroot` | both editions |
| `base/live-build/config/package-lists/installer.list.chroot` | both editions |
| `editions/lab/live-build/config/package-lists/lab.list.chroot` | «معمل» only |
| `editions/shield/live-build/config/package-lists/shield.list.chroot` | «درع» only |

Add a line, then check the name really exists in Debian before spending a build:

```sh
make verify
```

That runs `base/tools/verify-packages.py --suite bookworm` against the live
Debian archive and fails on any name it cannot find. A typo caught here costs a
second; caught in `lb build` it costs the build.

Removing a package is deleting its line. Two cautions:

* something else may depend on it. `--apt-recommends false` hides that, because
  apt will not add the missing dependency as a recommendation.
* the shield edition's `apps/shield_admin/checks.py` checks for its own packages.
  Removing one of them turns that control into a "not applied" finding, which is
  honest but visible.

---

## 10. Version and checksum

The version comes from the `VERSION` file at the repository root and is stamped
into the ISO filename, the boot menu title and the image's own
`/etc/labshield/version-number`.

Bump it for every change you publish. Rebuilding under the same filename
silently changes the bytes behind a link you have already handed out, and a
checksum you gave yesterday stops matching today.

```sh
printf '0.3.2\n' > VERSION
```

**A trap worth knowing.** `git` decides whether a file changed by size and
modification time first. An edit that keeps the size the same, such as `0.3.0`
to `0.3.1`, can be invisible to `git add` and the commit goes out without it.
After committing a version bump, check the committed value, not the file on
disk:

```sh
git show HEAD:VERSION
```

If it shows the old value, `touch` the file and commit again.

The checksum is written by the build:

```sh
(cd dist && sha256sum lab-shield-lab-0.3.1-20261225-amd64.iso > lab-shield-lab-0.3.1-20261225-amd64.iso.sha256)
```

If you need to recompute it by hand for any reason, that one line is the whole
job. Publish the `.sha256` next to the ISO, never instead of it.

---

## 11. Publish

Each edition has a stable release tag, so a rebuild replaces the asset instead
of piling up releases:

* tag `iso-lab` holds `lab-shield-lab-<version>-<date>-amd64.iso` and its `.sha256`
* tag `iso-shield` holds `lab-shield-shield-<version>-<date>-amd64.iso` and its `.sha256`

The CI does this in the step "attach the ISO to a release" with `gh release
upload --clobber`. By hand:

```sh
gh release view iso-lab || gh release create iso-lab --title "lab-shield lab live image"
gh release upload iso-lab dist/lab-shield-lab-0.3.1-20261225-amd64.iso \
  dist/lab-shield-lab-0.3.1-20261225-amd64.iso.sha256 --clobber
```

Note that the release asset is the permanent delivery point. Artifact storage on
the free plan is capped, and the CI's artifact upload is allowed to fail for that
reason; the release upload is what matters.

If you change `.github/workflows/build.yml` with a personal access token, the
push is refused unless the token carries the `workflow` scope. Without it, edit
the file in the GitHub web editor, which commits with your browser session.

---

## 12. The pitfalls we actually hit

Each of these cost real time. They are in the order you are likely to meet them.

**1. Hooks that never run.** Debian's live-build reads
`config/hooks/normal/*.hook.chroot`. Ubuntu's live-build 3.0~a57 reads only
`config/hooks/*.chroot` at the top level and silently ignores `normal/`. The
symptom is a build that prints "Begin executing hooks..." and then does nothing:
no Arabic defaults, no units, no panel. `base/tools/build.sh` copies every
`normal/*.hook.chroot` up one level before building, so both layouts run them.
If you invoke `lb build` yourself, you lose that copy.

**2. No boot record.** On some hosts live-build produces an image with no El
Torito record, which cannot boot. `build.sh` checks for a real boot record
(`xorriso -report_el_torito`), and if it is missing it rebuilds the ISO with
`xorriso -as mkisofs` and isolinux. That path needs `isolinux` and
`syslinux-utils`; without them you get a warning and an unbootable file.

**3. The boot menu waits forever.** The live image ships `timeout 0`, which is
right for a person and wrong for every automated boot. `build.sh` patches it to
`timeout 50` (5 seconds) inside the finished ISO.

**4. A black screen after the display manager.** `--apt-recommends false` means
`xfce4` does not drag in an X server. `xserver-xorg` is named explicitly in
`desktop.list.chroot` for that reason. If you trim that list, keep it.

**5. The Arabic font check.** `fonts-noto-core` ships Naskh Arabic, and the hook
verifies it with `fc-match` instead of trusting the package name. If the check
warns, the desktop will show boxes instead of Arabic letters.

**6. An audit gate that only knew one edition.** The CI audit step checks the
image's own files. A check written as `usr/lib/labhub/ui/index.html` fails every
`shield` build, because that edition has no labhub. The gate now picks the path
by edition:

```yaml
if [ "${{ matrix.edition }}" = "lab" ]; then
  check "the panel page reads the program language" "unsquashfs -cat /tmp/fs.squashfs usr/lib/labhub/ui/index.html 2>/dev/null | grep -q LABSHIELD_LANG"
else
  check "the panel page reads the program language" "unsquashfs -cat /tmp/fs.squashfs usr/lib/shield/ui/index.html 2>/dev/null | grep -q LABSHIELD_LANG"
fi
```

Any new gate that reads a file inside the image has to answer the same question
for both editions.

**7. Answering the second question on the serial console.** The chooser prints
`LABSHIELD-LANGUAGE-ASK system` and `LABSHIELD-LANGUAGE-ASK program` to
`/dev/ttyS0`. The first marker always arrives. The second does not: by then a
getty owns the port, and the write can be lost. A capture script that waits for
the second marker waits out the question's own 25 second window and then sends
its keypress to nothing, so the program language silently stays at its default.
`base/tools/capture-shots.sh` therefore answers on a fixed four second delay
after the first answer and proves the result from the session line instead:

```
LABSHIELD-SESSION: language=en program=ar lang=en_US.UTF-8
```

That line, printed by `/usr/local/bin/labshield-session-report`, names both
settings the session actually came up with. It is the evidence. A picture of a
black console is not.

**8. A version bump that never happened.** See section 10: same-size edits can
be invisible to git. Check `git show HEAD:VERSION` after committing.

**9. A custom X session and lightdm autologin.** An attempt to ask the question
from inside a custom `xsessions` entry, with lightdm's
`autologin-session=` pointing at it, ended with lightdm showing its greeter
instead. The mechanism that works is the one in the tree: ask on `tty1` from a
systemd unit ordered `Before=lightdm.service`, write the answers, then let
lightdm start a stock XFCE session.

**10. A black framebuffer in QEMU.** With `-display none` the framebuffer came
back black even for the boot menu, so there was nothing to photograph.
`capture-shots.sh` attaches `-vnc 127.0.0.1:9 -vga std` and takes `screendump`
pictures through the monitor socket. The boot test still uses `-display none`,
because it reads text, not pixels.

**11. Output owned by root.** The build runs under `sudo`, so `dist/` and
`build/` end up owned by root. If a later step as your own user cannot write
there:

```sh
sudo chown -R "$(id -u):$(id -g)" dist build
```

**12. Artifact quota.** On a free plan the CI's artifact upload can fail with
"Artifact storage quota has been hit". That step is `continue-on-error: true`
for this reason: the ISO still reaches the release, and the run still counts.

---

## 13. What is not automated

Stated plainly, because the documentation should not promise more than the
tests prove:

* a full unattended **install** to disk. The live session is tested; the
  Calamares install is not.
* the **signed-in view** of either panel. The automated login does not get past
  the password prompt, so every screenshot shows the page behind the sign-in
  dialog.
* anything on **real hardware**. Every test is QEMU, 2 GB of RAM, emulated
  graphics.
* the XFCE **panel bar** direction. The panel page mirrors for Arabic; the bar
  with the launcher icons stays left to right.

`docs/VERIFICATION.md` keeps the current list of what was proven and how.

---

## 14. Quick reference

```sh
# once
sudo apt-get install -y --no-install-recommends \
  live-build debootstrap squashfs-tools xorriso isolinux syslinux-common \
  syslinux-efi syslinux-utils grub-efi-amd64-bin grub-pc-bin mtools dosfstools \
  qemu-system-x86 ovmf python3-yaml debian-archive-keyring

# sanity before a build
make lint && make test && make verify

# build
sudo base/tools/build.sh --edition lab    --out dist --acceptance
sudo base/tools/build.sh --edition shield --out dist --acceptance

# test an ISO without rebuilding
./base/tools/acceptance-qemu.sh --iso dist/<iso> --edition lab \
  --log dist/boot-lab.log --report dist/acceptance-lab.json --memory 2048 --timeout 900

# photograph both settings, crossed
bash base/tools/capture-shots.sh --iso dist/<iso> --edition lab --out shots \
  --system-lang en --program-lang ar --tag sys-en-prog-ar --timeout 320
bash base/tools/capture-shots.sh --iso dist/<iso> --edition lab --out shots \
  --system-lang ar --program-lang en --tag sys-ar-prog-en --timeout 320

# clean
make clean
```
