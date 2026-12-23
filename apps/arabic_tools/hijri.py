"""Hijri (Islamic) calendar conversion, stdlib only.

Uses the arithmetic (tabular) Islamic calendar, the Kuwaiti algorithm. It is
the calendar most software uses when no authority data is available, and it
runs entirely offline.

Honest limitation: the observed Hijri month can start one day earlier or later
than the tabular calculation, depending on the local sighting or the authority
in the country. Egypt's Dar al-Ifta announces the start of months; for legal or
religious dates, treat this as a planning aid and confirm against the official
announcement. Every output carries `approx: true` for that reason.
"""

import datetime
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TABLE = os.path.join(_HERE, "hijri_table.json")
_table_cache = {}

MONTHS_AR = [
    "محرم", "صفر", "ربيع الأول", "ربيع الآخر", "جمادى الأولى", "جمادى الآخرة",
    "رجب", "شعبان", "رمضان", "شوال", "ذو القعدة", "ذو الحجة",
]

MONTHS_EN = [
    "Muharram", "Safar", "Rabi al-Awwal", "Rabi al-Thani", "Jumada al-Ula",
    "Jumada al-Akhira", "Rajab", "Shaban", "Ramadan", "Shawwal",
    "Dhu al-Qida", "Dhu al-Hijja",
]

WEEKDAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
WEEKDAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _gregorian_to_jd(year, month, day):
    if month <= 2:
        year -= 1
        month += 12
    a = year // 100
    b = 2 - a + a // 4
    if (year, month, day) >= (1582, 10, 15):
        return int(365.25 * (year + 4716)) + int(30.6001 * (month + 1)) + day + b - 1524
    return int(365.25 * (year + 4716)) + int(30.6001 * (month + 1)) + day - 1524


def _jd_to_gregorian(jd):
    jd = int(jd) + 0.5
    z = int(jd)
    f = jd - z
    if z < 2299161:
        a = z
    else:
        alpha = int((z - 1867216.25) / 36524.25)
        a = z + 1 + alpha - alpha // 4
    b = a + 1524
    c = int((b - 122.1) / 365.25)
    d = int(365.25 * c)
    e = int((b - d) / 30.6001)
    day = b - d - int(30.6001 * e) + f
    month = e - 1 if e < 14 else e - 13
    year = c - 4716 if month > 2 else c - 4715
    return year, month, int(day)


def gregorian_to_hijri(year, month, day):
    """Return (hijri_year, hijri_month, hijri_day)."""
    jd = _gregorian_to_jd(year, month, day)
    l = jd - 1948440 + 10632
    n = (l - 1) // 10631
    l = l - 10631 * n + 354
    j = ((10985 - l) // 5316) * ((50 * l) // 17719) + (l // 5670) * ((43 * l) // 15238)
    l = (l - ((30 - j) // 15) * ((17719 * j) // 50)
         - (j // 16) * ((15238 * j) // 43) + 29)
    h_month = (24 * l) // 709
    h_day = l - (709 * h_month) // 24
    h_year = 30 * n + j - 30
    return h_year, h_month, h_day


def hijri_to_gregorian(h_year, h_month, h_day):
    """Return (year, month, day) in the Gregorian calendar."""
    jd = (int((11 * h_year + 3) / 30) + 354 * h_year + 30 * h_month
          - int((h_month - 1) / 2) + h_day + 1948440 - 385)
    return _jd_to_gregorian(jd)


def format_ar(h_year, h_month, h_day, weekday=None):
    text = "%d %s %d هـ" % (h_day, MONTHS_AR[h_month - 1], h_year)
    if weekday is not None:
        text = "%s، %s" % (WEEKDAYS_AR[weekday], text)
    return text


def format_en(h_year, h_month, h_day, weekday=None):
    text = "%d %s %d AH" % (h_day, MONTHS_EN[h_month - 1], h_year)
    if weekday is not None:
        text = "%s, %s" % (WEEKDAYS_EN[weekday], text)
    return text


def today_hijri(date=None):
    date = date or datetime.date.today()
    h_year, h_month, h_day = gregorian_to_hijri(date.year, date.month, date.day)
    return {
        "hijri": {"year": h_year, "month": h_month, "day": h_day},
        "ar": format_ar(h_year, h_month, h_day, date.weekday()),
        "en": format_en(h_year, h_month, h_day, date.weekday()),
        "approx": True,
    }


def load_table(path=None):
    """Load the month-start table shipped with the package (cached)."""
    path = path or DEFAULT_TABLE
    if path in _table_cache:
        return _table_cache[path]
    try:
        with open(path, encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, ValueError):
        _table_cache[path] = None
        return None
    months = {}
    for key, value in raw.get("months", {}).items():
        year, month = key.split("-")
        months[(int(year), int(month))] = datetime.date.fromisoformat(value)
    table = {"source": raw.get("source", ""), "generated": raw.get("generated", ""),
             "months": months, "path": path}
    _table_cache[path] = table
    return table


def to_hijri(date, table_path=None):
    """Hijri date for a Gregorian date.

    Prefers the shipped authority table; falls back to the arithmetic calendar
    when the date is outside the table's range. The returned dict always says
    which one answered, so the UI can be honest about the source.
    """
    table = load_table(table_path)
    if table:
        starts = table["months"]
        key = (date.year, date.month)
        candidate = None
        for (h_year, h_month), start in starts.items():
            if start <= date:
                nxt = starts.get((h_year, h_month + 1))
                if nxt is None:
                    continue
                if date < nxt:
                    candidate = (h_year, h_month, (date - start).days + 1)
                    break
        if candidate:
            h_year, h_month, h_day = candidate
            return {
                "year": h_year, "month": h_month, "day": h_day,
                "source": "table",
                "source_detail": table["source"],
                "approx": False,
                "ar": format_ar(h_year, h_month, h_day, date.weekday()),
                "en": format_en(h_year, h_month, h_day, date.weekday()),
            }
    h_year, h_month, h_day = gregorian_to_hijri(date.year, date.month, date.day)
    return {
        "year": h_year, "month": h_month, "day": h_day,
        "source": "tabular",
        "source_detail": "arithmetic Islamic calendar; can be one day off an authority",
        "approx": True,
        "ar": format_ar(h_year, h_month, h_day, date.weekday()),
        "en": format_en(h_year, h_month, h_day, date.weekday()),
    }


def today_hijri(date=None, table_path=None):
    return to_hijri(date or datetime.date.today(), table_path)
