# HANDOVER — Lab («معمل») and Shield («درع») Linux editions

Written 24 Dec 2026, 12:10 EET, while the project was at version 0.1.0. Read this whole file
before you run anything. It is the engineering history, not the current status: the defects in
§6 were closed on 25 Dec, and `docs/VERIFICATION.md` is the ledger that says what is proven now.
Where the two disagree, `docs/VERIFICATION.md` is right.

---

## 1. What the project is

Two independent Linux editions built from one shared, reproducible Debian 12 ("bookworm")
base:

- **«معمل» (Lab, edition name `lab`)** — for school and training labs. Target hardware: 2 GB
  RAM. Needs an offline package mirror, curriculum content and one-machine lab management.
- **«درع» (Shield, edition name `shield`)** — a PDPL readiness workstation. Disk encryption
  by default, no telemetry, local accounts, exportable audit logs, Arabic admin panel.

Hard rules from the owner of the project, do not break them:

- Never say an edition is "compliant" or "certified". Say "supports PDPL controls" or
  "PDPL readiness workstation". The appendix has a two-column table separating the controls
  we provide from the duties the organisation still has.
- No Ubuntu name or logo anywhere (Canonical marks). Debian base only.
- Arabic first, English available.
- Everything shipped must say what was tested and on what. Never claim hardware support or
  security properties that were not measured.
- The owner's rule for the repo: source and scripts in the tree, **never the ISO**. The ISO is
  a build artifact only.

## 2. Where everything lives

- Repo: <https://github.com/younus-ms/lab-shield-linux> (public, one branch `main`).
  Two workflow files: `.github/workflows/build.yml` (build, audit, boot, release) and
  `.github/workflows/shots.yml` (photograph an ISO a build run already produced).
- The repository is the only copy that matters. `git clone` and work in your own checkout;
  there is no working copy kept elsewhere.

Tree layout (only the parts that matter):

```
base/live-build/auto/config                     live-build configuration, shared by both editions
base/live-build/config/package-lists/*.list.chroot
base/live-build/config/hooks/live/*.hook.live    run by live-config in the live session
base/live-build/config/hooks/normal/*.hook.chroot run inside the chroot during the build
base/live-build/config/includes.chroot/          files copied into the image's filesystem
base/live-build/calamares/                       installer settings and branding
base/tools/build.sh                              THE build: assembles the tree, runs lb build,
                                                 then rebuilds the ISO itself (see §4)
base/tools/acceptance-qemu.sh                    boots the ISO in QEMU and checks it
base/tools/mirror-build.py                       builds the offline package mirror (local, tested)
base/tools/verify-packages.py                    checks every package name against the archive
editions/lab/live-build/                         Lab overlay (package list, partition.conf, settings)
editions/shield/live-build/                      Shield overlay
apps/arabic_tools/                               prayer times, Hijri date, CLI
apps/labhub/                                     lab management server + agent + Arabic UI
apps/shield_admin/                               Shield admin panel + checks
apps/audit_export/                               audit log export with tamper detection
tests/                                           run with: sh tests/run-all.sh
docs/                                            ARCHITECTURE, BUILD, LAB-EDITION, SHIELD-EDITION,
                                                 VERIFICATION, APPENDIX-AR.md (+ PDF/DOCX delivered)
.github/workflows/build.yml                      the only CI workflow
```

## 3. How to build (exact)

Everything happens in GitHub Actions because the build needs root and about 12 GB of disk.

```
GitHub → Actions → build-iso → Run workflow
  edition: lab | shield | both
```

A push to `main` touching `base/**`, `editions/**`, `apps/**`, `VERSION` or the workflow also
starts a build; the default matrix is `lab` only, to save minutes. `concurrency` cancels an
older run when a newer commit arrives.

On the runner (ubuntu-24.04) the job:

1. installs `live-build debootstrap squashfs-tools xorriso isolinux syslinux-* grub-* qemu-system-x86 ovmf`
2. verifies every package name against the Debian archive (`base/tools/verify-packages.py`)
3. runs `sudo -E ./base/tools/build.sh --edition <edition> --out dist`
4. boots the ISO in QEMU (`base/tools/acceptance-qemu.sh`, 45 min cap, software emulation — the
   runner has no KVM)
5. uploads `dist/` as the artifact `lab-shield-<edition>` (the ISO is ~1.0 GB) and writes a
   job summary with the acceptance JSON, the build info, the ISO structure and the list of
   self-test files found inside the image.

Locally (on a machine with root) the same build is:

```
sudo base/tools/build.sh --edition lab --out dist
sudo base/tools/acceptance-qemu.sh --iso dist/*.iso --edition lab --log /tmp/boot.log \
     --report /tmp/acceptance.json --memory 2048 --timeout 2700
```

## 4. The four things that took a whole day to find — do not rediscover them

**4.1 live-build's binary stage is broken on this runner.** It produced an ISO containing only
`/.disk`, `/SHA256SUMS` and `/live/*` — no `/isolinux`, no El Torito boot record, and none of
the live hooks. `build.sh` therefore does the bootable part itself, after `lb build`:

- installs isolinux from the host packages into `binary/isolinux/`,
- writes its own `isolinux.cfg` (two entries: normal and safe mode; `serial 0 115200` and
  `console 0` so the bootloader talks to the serial port; `timeout 50` so it boots by itself),
- copies `config/hooks/live/*.hook.live` to `binary/lib/live/config/<name>` where live-boot
  looks for them,
- rebuilds the ISO with `xorriso -as mkisofs … -b isolinux/isolinux.bin -c isolinux/boot.cat
  -no-emul-boot -boot-load-size 4 -boot-info-table -isohybrid-mbr …`,
- fails the build (`exit 6`) if the finished image has no El Torito boot image, and
  (`exit 7`) if the self-test files are missing from the image.

**4.2 isolinux cannot follow symlinks.** live-build leaves `/live/vmlinuz` and
`/live/initrd.img` as symlinks to the versioned files, and the bootloader reports
`Loading /live/vmlinuz failed: No such file or directory`. `build.sh` now copies real files
over those two names before building the ISO.

**4.3 The live image runs sysvinit, not systemd.** Confirmed from the guest itself: `systemctl`
prints *"System has not been booted with systemd as init system (PID 1). Can't operate."* and
the boot log shows `INIT: Entering runlevel: 2` followed by rc-style service starts. The
package list installs `systemd-sysv`, but that is not what ends up as PID 1.
**This is a product defect, not a curiosity:** `apps/labhub/units/labhub-server.service` and
`apps/shield_admin/units/shield-admin.service` are systemd units, so on the live image they do
not start. See §6 for the agreed fix.

**4.4 Reading the boot.** The serial console is the only window into the guest:
`-serial file:$LOG`, the kernel command line carries `console=tty0 console=ttyS0,115200n8`,
and the bootloader config carries `serial 0 115200` / `console 0`. `acceptance-qemu.sh` also
takes a VGA screendump at 12 s, 180 s and at timeout (`*.ppm` in the artifact), presses Enter
at the boot menu through the QEMU monitor, and dumps the last 60 serial lines, the firmware
messages and the screen list when it fails.

## 5. What is proven, and how

Proven, from a real QEMU boot of a real build:

- The ISO builds reproducibly on the runner: `lab-shield-lab-0.1.0-20261224-amd64.iso`,
  1,074,341,888 bytes, sha256 `3d5882cd7578d92eaa87c54cb3908b05740aad1f84b6e9ca4b7a1c81ed00d662`
  (run #31; later runs rebuild with the same recipe and a new date stamp).
- The image has an El Torito boot record and an MBR (`Boot record : El Torito , MBR isohybrid`).
- It boots: isolinux menu → kernel → initramfs → live system, reaching runlevel 2 with
  `dnsmasq`, `dbus`, `cron`, `nginx` started and X coming up (run #38, run #44 serial logs).
- Every package name in both editions exists in the bookworm archive.
- Local tests pass (`sh tests/run-all.sh`): prayer times within 2 minutes of Aladhan on three
  dates, Hijri table, labhub end-to-end, Shield checks flipping when broken, audit export
  tamper detection, a real offline mirror built and used by `apt-get update/download`,
  Calamares YAML parses.

Still not proven as of 0.1.0, and still true unless `docs/VERIFICATION.md` says otherwise:

- The installer has never completed an install. No unattended install is automated.
- The offline mirror has never been produced in CI, only locally.
- UEFI boot is not in the image at all (BIOS/isolinux only).
- No real hardware has ever been touched.

Closed since (25 Dec, both editions): the in-guest self-test prints its JSON line, the guest
runs systemd, and the Shield edition is built and boots. See `docs/VERIFICATION.md` §2.

## 6. The two problems of 0.1.0 and how they were closed

Status: both are closed in 0.3.1. The guest self-test prints its line for both editions and
`init` is systemd inside the guest (`docs/VERIFICATION.md` §2). What follows is the reasoning
that got there, kept because it explains the code in `build.sh` and the acceptance script.

### 6.1 In-guest self-test does not fire — decided: stop chasing it

`/usr/local/sbin/labshield-selftest` (plus `/etc/init.d/labshield-selftest`, an
`/etc/rc2.d/S99labshield-selftest` symlink and a systemd unit) is inside the image — the build
verifies that from the squashfs — and it should write
`LABSHIELD-SELFTEST: {…json…}` to `/dev/ttyS0`. It has never appeared; neither have its own
`LABSHIELD-SELFTEST-START` / `LABSHIELD-SELFTEST-INIT` markers, so the trigger, not the script,
is the problem.

**The owner's decision (24 Dec, 12:07 EET): stop spending time on this.** Replace the single
in-guest acceptance with a two-part one and say exactly what each part proves:

1. **Boot evidence from the guest** — the QEMU serial log must show the live system reaching
   runlevel 2 with the edition's services starting. Grep the log; do not require the self-test.
2. **Offline checks against the image's own filesystem** — `unsquashfs -l`/`-ll` the squashfs
   and assert: Calamares present, Arabic Naskh font present, `ar_EG.UTF-8` locale generated,
   labhub/Shield files and units present, `/etc/labshield/edition` correct, sysv init scripts
   for our services present.

Write the report as: "the image boots to a live system with these services; these checks are
offline checks on the image plus the boot log; the in-guest self-test is not working yet".

### 6.2 sysvinit vs systemd — this is the defect to fix

The user's instruction: fix it before either edition is handed over; do not list it as a known
gap. Pick the cheaper reliable path and **prove it from the guest**, the same way the boot was
proven.

Recommended path (cheap, works under both inits): ship a proper `/etc/init.d` script for each
of our services and enable it with an `/etc/rc2.d/S…` symlink, keeping the systemd units too.
Under sysvinit the init script runs directly; under systemd, systemd's sysv-generator wraps the
same script. Do it in `build.sh` where the other symlinks are already created (git cannot carry
file modes or symlinks and the repo is edited through the web editor), for:

- `labhub-server` — `/usr/bin/python3 /usr/lib/labhub/labhub_server.py --data /var/lib/labhub --port 8099`
- `shield-admin` — `/usr/bin/python3 /usr/lib/shield/shield_admin.py --listen 127.0.0.1 --port 8100 --data /var/lib/shield --root /`

Then prove it: the acceptance must find `Starting labhub-server` (or the shield equivalent) in
the serial log **and** a live process (`pgrep -f labhub_server.py`). If sysv scripts still do not
run, the alternative is to force systemd as init (purge `sysvinit-core` in a chroot hook, install
`systemd-sysv` last) and prove `ps -p 1` says `systemd` in the guest.

## 7. Run numbers that matter

| Run | What it settled |
| --- | --- |
| #22 | first ISO produced (1,074,335,744 bytes) |
| #24 | boot step died in 0 s: `dist/` was root-owned, the runner could not write the log |
| #28 | boot step ran 45 min with an empty serial log |
| #31 | job summary proved the image had no `/isolinux` and no El Torito record |
| #32/#33 | explicit isolinux build added a real boot record |
| #37 | bootloader ran; `Loading /live/vmlinuz failed` (symlinks) |
| #38 | kernel booted, live system started its services |
| #44 | full serial log: sysvinit confirmed, self-test still silent |
| #50 | fail-fast check passed: the self-test files are inside the image |

Run pages: `https://github.com/younus-ms/lab-shield-linux/actions/runs/<id>`.

## 8. Things that will bite you

- **Editing the repo.** `git clone`, commit and push as usual; the repository is public now.
  Files under `.github/workflows/` are the one exception: a push made with a token that lacks
  the `workflow` scope is refused, and a push made from inside a workflow run is refused too.
  Edit those two files in the GitHub web editor, or push with a token that carries the
  `workflow` scope.
- **Reading CI logs.** The HTML log view often refuses to expand long steps. Put what you need
  into the job summary instead (the workflow already does this for the acceptance JSON, the
  build info, the ISO structure, the last 40 lines of the live-build log and the self-test file
  listing).
- **Actions minutes.** A run costs roughly 15–50 minutes. A failing boot
  test burns the full 45-minute cap. Make the build fail fast when the image is wrong.
- **`set -euo pipefail` in `build.sh`.** A `grep -q` inside a pipeline can make a correct check
  look like a failure (this happened). Use a variable and a `case` instead of a pipe.
- **The build host's `dist/` is root-owned** after `sudo build.sh`; the workflow chowns it.
- **Arabic appendix.** `docs/APPENDIX-AR.md` (and the delivered PDF/DOCX) describes the build as
  it was before the ISO work in §4. It must be re-read and corrected before it is handed to a
  customer: the build no longer produces a bootable image through live-build alone.

## 9. Next steps, in order

Done since this was written: 1, 2, 3 and the docs in 6 (`docs/VERIFICATION.md` is the current
ledger). Still open:

1. Produce the offline mirror as a second artifact (`base/tools/mirror-build.py`).
2. Automate an unattended install and a boot of the installed disk. That is the only way to
   claim "installs on 2 GB".
3. Add UEFI boot (`grub-efi`) and test it in QEMU with OVMF.
4. Re-read `docs/APPENDIX-AR.md` against the current build before it goes to a customer.
