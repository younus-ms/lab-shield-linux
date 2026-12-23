#!/usr/bin/env python3
"""Tests for arabic-tools: prayer times, Hijri calendar, CLI."""

import datetime
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "apps", "arabic_tools")
sys.path.insert(0, APP)

import hijri  # noqa: E402
import praytimes  # noqa: E402


def minutes(value):
    return int(value[:2]) * 60 + int(value[3:])


class PrayerTimesTest(unittest.TestCase):
    def test_matches_recorded_api_values(self):
        with open(os.path.join(HERE, "fixtures", "prayer-reference.json"), encoding="utf-8") as handle:
            reference = json.load(handle)
        for case in reference["cases"]:
            engine = praytimes.PrayerTimes(method=case["method"])
            got = engine.compute(datetime.date.fromisoformat(case["date"]),
                                 case["lat"], case["lng"], case["tz_offset"])
            for name, expected in case["expected"].items():
                self.assertLessEqual(abs(minutes(got[name]) - minutes(expected)), 2,
                                     "%s %s: got %s expected %s" % (case["date"], name,
                                                                    got[name], expected))

    def test_next_prayer_is_in_the_future(self):
        engine = praytimes.PrayerTimes()
        now = datetime.datetime(2026, 12, 23, 13, 5)
        name, when = engine.next_prayer(now, 30.0444, 31.2357, 2.0)
        self.assertGreater(when, now)
        self.assertIn(name, praytimes.ORDER)

    def test_unknown_method_is_rejected(self):
        with self.assertRaises(ValueError):
            praytimes.PrayerTimes(method="NoSuchMethod")

    def test_times_are_ordered(self):
        engine = praytimes.PrayerTimes()
        times = engine.compute(datetime.date(2026, 12, 23), 30.0444, 31.2357, 2.0)
        ordered = [minutes(times[name]) for name in
                   ("fajr", "sunrise", "dhuhr", "asr", "maghrib", "isha")]
        self.assertEqual(ordered, sorted(ordered))


class HijriTest(unittest.TestCase):
    def test_table_matches_the_reference_calendar(self):
        info = hijri.to_hijri(datetime.date(2026, 12, 23))
        self.assertEqual(info["source"], "table")
        self.assertEqual((info["year"], info["month"], info["day"]), (1448, 7, 14))

    def test_month_boundaries(self):
        first = hijri.to_hijri(datetime.date(2026, 12, 10))
        before = hijri.to_hijri(datetime.date(2026, 12, 9))
        self.assertEqual((first["month"], first["day"]), (7, 1))
        self.assertEqual((before["month"], before["day"]), (6, 29))

    def test_tabular_fallback_outside_the_table(self):
        info = hijri.to_hijri(datetime.date(2040, 5, 1))
        self.assertEqual(info["source"], "tabular")
        self.assertTrue(info["approx"])

    def test_round_trip(self):
        for date in (datetime.date(2026, 1, 1), datetime.date(2027, 2, 8),
                     datetime.date(2029, 12, 31)):
            year, month, day = hijri.gregorian_to_hijri(date.year, date.month, date.day)
            back = hijri.hijri_to_gregorian(year, month, day)
            self.assertEqual(back, (date.year, date.month, date.day))


class CliTest(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(APP, "cli.py"), *args],
                              capture_output=True, text=True, timeout=60)

    def test_hijri_json(self):
        result = self.run_cli("hijri", "--date", "2026-12-23", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["day"], 14)

    def test_prayer_json_has_all_prayers(self):
        result = self.run_cli("prayer", "--city", "cairo", "--date", "2026-12-23", "--json")
        payload = json.loads(result.stdout)
        for name in ("fajr", "sunrise", "dhuhr", "asr", "maghrib", "isha"):
            self.assertRegex(payload[name], r"^\d\d:\d\d$")

    def test_next_json(self):
        result = self.run_cli("next", "--city", "cairo", "--json")
        payload = json.loads(result.stdout)
        self.assertIn(payload["prayer"], ("fajr", "dhuhr", "asr", "maghrib", "isha"))


if __name__ == "__main__":
    unittest.main()
