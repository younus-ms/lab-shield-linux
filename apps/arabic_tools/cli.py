#!/usr/bin/env python3
"""arabic-tools command line: Hijri date and prayer times, offline.

Examples:
    arabic-tools hijri
    arabic-tools prayer --city cairo
    arabic-tools next --city alexandria
    arabic-tools hijri --date 2027-02-08 --json
"""

import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import hijri
import praytimes

CITIES = {
    # name: (lat, lng, tz name, method)
    "cairo": (30.0444, 31.2357, "Africa/Cairo", "Egypt"),
    "giza": (30.0131, 31.2089, "Africa/Cairo", "Egypt"),
    "alexandria": (31.2001, 29.9187, "Africa/Cairo", "Egypt"),
    "mansoura": (31.0409, 31.3785, "Africa/Cairo", "Egypt"),
    "assiut": (27.1809, 31.1837, "Africa/Cairo", "Egypt"),
    "aswan": (24.0889, 32.8998, "Africa/Cairo", "Egypt"),
    "riyadh": (24.7136, 46.6753, "Asia/Riyadh", "Makkah"),
    "makkah": (21.3891, 39.8579, "Asia/Riyadh", "Makkah"),
    "dubai": (25.2048, 55.2708, "Asia/Dubai", "Dubai"),
    "doha": (25.2854, 51.5310, "Asia/Qatar", "Qatar"),
    "kuwait": (29.3759, 47.9774, "Asia/Kuwait", "Kuwait"),
    "amman": (31.9454, 35.9284, "Asia/Amman", "MWL"),
    "khartoum": (15.5007, 32.5599, "Africa/Khartoum", "Egypt"),
}

CONFIG_PATH = os.path.expanduser("~/.config/arabic-tools/config.json")


def load_config():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


def tz_offset(name, when):
    """UTC offset in hours for a timezone name at a given local datetime."""
    try:
        from zoneinfo import ZoneInfo
        offset = when.replace(tzinfo=ZoneInfo(name)).utcoffset()
        return offset.total_seconds() / 3600.0
    except Exception:
        fixed = {"Africa/Cairo": 2.0, "Asia/Riyadh": 3.0, "Asia/Dubai": 4.0,
                 "Asia/Qatar": 3.0, "Asia/Kuwait": 3.0, "Asia/Amman": 3.0,
                 "Africa/Khartoum": 2.0}
        return fixed.get(name, 0.0)


def resolve_place(args):
    config = load_config()
    city = (args.city or config.get("city") or "cairo").lower()
    if city not in CITIES:
        raise SystemExit("unknown city: %s (known: %s)" % (city, ", ".join(sorted(CITIES))))
    lat, lng, tz_name, method = CITIES[city]
    return {
        "city": city,
        "lat": args.lat if args.lat is not None else config.get("lat", lat),
        "lng": args.lng if args.lng is not None else config.get("lng", lng),
        "tz_name": config.get("tz", tz_name),
        "method": args.method or config.get("method") or method,
        "asr": config.get("asr", "standard"),
    }


def cmd_hijri(args):
    when = datetime.date.fromisoformat(args.date) if args.date else datetime.date.today()
    info = hijri.to_hijri(when)
    info["gregorian"] = when.isoformat()
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=1))
        return 0
    text = info["ar"] if args.lang == "ar" else info["en"]
    print(text)
    print("%s / %s" % (when.strftime("%Y-%m-%d"), when.strftime("%A")))
    if info["source"] == "tabular":
        print("(حساب تقريبي / approximate calculation)" if args.lang == "ar"
              else "(approximate calculation)")
    return 0


def _prayer_table(args, place, when):
    offset = tz_offset(place["tz_name"], datetime.datetime.combine(when, datetime.time(12, 0)))
    engine = praytimes.PrayerTimes(method=place["method"], asr=place["asr"])
    times = engine.compute(when, place["lat"], place["lng"], offset)
    return engine, times


def cmd_prayer(args):
    place = resolve_place(args)
    when = datetime.date.fromisoformat(args.date) if args.date else datetime.date.today()
    engine, times = _prayer_table(args, place, when)
    names = praytimes.PRAYER_NAMES_AR if args.lang == "ar" else praytimes.PRAYER_NAMES_EN
    if args.json:
        payload = {key: times[key] for key in praytimes.ORDER}
        payload.update({"city": place["city"], "method": place["method"],
                        "date": when.isoformat(), "hijri": hijri.to_hijri(when)["en"]})
        print(json.dumps(payload, ensure_ascii=False, indent=1))
        return 0
    print(("%s - %s" % (place["city"], when.isoformat())))
    print(hijri.to_hijri(when)["ar" if args.lang == "ar" else "en"])
    for key in praytimes.ORDER:
        print("%-9s %s" % (names[key], times[key]))
    return 0


def cmd_next(args):
    place = resolve_place(args)
    now = datetime.datetime.now()
    offset = tz_offset(place["tz_name"], now)
    engine = praytimes.PrayerTimes(method=place["method"], asr=place["asr"])
    name, when = engine.next_prayer(now, place["lat"], place["lng"], offset)
    label = (praytimes.PRAYER_NAMES_AR if args.lang == "ar" else praytimes.PRAYER_NAMES_EN)[name]
    minutes = int((when - now).total_seconds() // 60)
    if args.json:
        print(json.dumps({"prayer": name, "at": when.isoformat(timespec="minutes"),
                          "in_minutes": minutes, "city": place["city"]}, ensure_ascii=False))
        return 0
    print("%s %s  (%s)" % (label, when.strftime("%H:%M"), "+%d min" % minutes))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="arabic-tools", description="Hijri date and prayer times, offline")
    sub = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--lang", choices=["ar", "en"], default="ar")
    common.add_argument("--json", action="store_true")

    p_hijri = sub.add_parser("hijri", parents=[common], help="Hijri date for today or a given day")
    p_hijri.add_argument("--date")
    p_hijri.set_defaults(func=cmd_hijri)

    p_prayer = sub.add_parser("prayer", parents=[common], help="prayer times for a day")
    p_prayer.add_argument("--city")
    p_prayer.add_argument("--date")
    p_prayer.add_argument("--method")
    p_prayer.add_argument("--lat", type=float)
    p_prayer.add_argument("--lng", type=float)
    p_prayer.set_defaults(func=cmd_prayer)

    p_next = sub.add_parser("next", parents=[common], help="next prayer from now")
    p_next.add_argument("--city")
    p_next.add_argument("--method")
    p_next.add_argument("--lat", type=float)
    p_next.add_argument("--lng", type=float)
    p_next.set_defaults(func=cmd_next)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
