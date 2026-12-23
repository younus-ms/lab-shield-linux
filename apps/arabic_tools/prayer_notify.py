#!/usr/bin/env python3
"""Desktop prayer notification daemon.

Runs in the session, wakes a minute before each prayer and posts an Arabic
notification (notify-send). It never phones home: everything is computed
locally from the coordinates in ~/.config/arabic-tools/config.json.

Usage:
    prayer_notify.py --once --dry-run     # print the next event and exit
    prayer_notify.py                      # run until stopped (systemd user unit)
"""

import argparse
import datetime
import json
import subprocess
import sys
import time
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cli
import praytimes


def notify(title, body, dry_run=False):
    if dry_run:
        print("[dry-run] %s | %s" % (title, body))
        return
    try:
        subprocess.run(["notify-send", "-a", "arabic-tools", "-i", "clock", title, body],
                       check=False, timeout=10)
    except (OSError, subprocess.SubprocessError):
        print("%s | %s" % (title, body))


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="report the next prayer and exit")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--city")
    parser.add_argument("--lead-minutes", type=int, default=1)
    args = parser.parse_args(argv)

    place = cli.resolve_place(argparse.Namespace(city=args.city, lat=None, lng=None, method=None))
    while True:
        now = datetime.datetime.now()
        offset = cli.tz_offset(place["tz_name"], now)
        engine = praytimes.PrayerTimes(method=place["method"], asr=place["asr"])
        name, when = engine.next_prayer(now, place["lat"], place["lng"], offset)
        if args.once:
            print(json.dumps({"prayer": name, "at": when.isoformat(timespec="minutes")},
                             ensure_ascii=False))
            return 0
        wait = (when - now).total_seconds() - args.lead_minutes * 60
        if wait > 0:
            time.sleep(min(wait, 900))
            continue
        label = praytimes.PRAYER_NAMES_AR[name]
        notify("موعد الصلاة", "%s بعد %d دقيقة" % (label, args.lead_minutes),
               dry_run=args.dry_run)
        # sleep past the event so the same prayer is not announced twice
        time.sleep(90)


if __name__ == "__main__":
    sys.exit(main())
