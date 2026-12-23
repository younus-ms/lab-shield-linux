#!/usr/bin/env python3
"""Regenerate hijri_table.json from the Aladhan calendar API.

Why this exists: the arithmetic (tabular) Islamic calendar can be one day off
the calendar an authority actually uses, and a one-day error matters for
Ramadan, Eid and payroll dates. This script records the first Gregorian day of
every Hijri month for a range of years, taken from aladhan.com's calendar
(Umm al-Qura based, "HJCoSA" method), so the shipped image shows the same
dates as that calendar without needing a network.

Run it when the table's last year is close (the image ships 1446-1452 by
default), then commit the new table:

    python3 tools/refresh_hijri_table.py --from 1446 --to 1455

Network is only needed at refresh time; the image itself stays offline.
"""

import argparse
import datetime
import json
import os
import sys
import time
import urllib.request

API = "https://api.aladhan.com/v1/hToG/%02d-%02d-%d"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hijri_table.json")


def fetch(day, month, year, retries=3):
    url = API % (day, month, year)
    last = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
            gregorian = payload["data"]["gregorian"]
            d, m, y = (int(x) for x in gregorian["date"].split("-"))
            return datetime.date(y, m, d)
        except Exception as exc:  # network hiccup: retry, then fail loudly
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise SystemExit("failed to fetch %s: %s" % (url, last))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", type=int, default=1446)
    ap.add_argument("--to", dest="end", type=int, default=1452)
    args = ap.parse_args()

    months = {}
    for year in range(args.start, args.end + 1):
        for month in range(1, 13):
            start = fetch(1, month, year)
            months["%d-%02d" % (year, month)] = start.isoformat()
            sys.stderr.write("%d-%02d -> %s\n" % (year, month, start))
            time.sleep(0.15)

    table = {
        "source": "aladhan.com calendar API (Umm al-Qura / HJCoSA), Hijri->Gregorian endpoint",
        "generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": "first Gregorian day of each Hijri month; local sighting can still differ by a day",
        "months": months,
    }
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(table, handle, ensure_ascii=False, indent=1, sort_keys=True)
        handle.write("\n")
    print("wrote %s with %d months" % (OUT, len(months)))


if __name__ == "__main__":
    main()
