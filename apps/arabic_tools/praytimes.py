"""Prayer time calculation.

Implements the public PrayTimes algorithm (Hamid Zarrabi-Zadeh, praytimes.org,
LGPL) in pure Python. No network, no external data files: everything is
computed from the date and coordinates, so the same code runs offline on a lab
machine with no internet.

Accuracy note: this is an astronomical calculation, not a religious ruling.
Times can differ by a minute or two from a local mosque's published timetable,
and high latitudes (above roughly 48 degrees) need rules this module does not
apply. Egypt (the default) is well inside the safe band.
"""

import datetime
import math

DEG = math.pi / 180.0

# angle-based methods: (fajr_angle, isha_angle)
METHODS = {
    "Egypt": (19.5, 17.5),          # Egyptian General Authority of Survey
    "MWL": (18.0, 17.0),            # Muslim World League
    "ISNA": (15.0, 15.0),           # Islamic Society of North America
    "Karachi": (18.0, 18.0),        # University of Islamic Sciences, Karachi
    "Makkah": (18.5, None),         # Umm al-Qura: Isha = 90 min after Maghrib
    "Dubai": (18.2, 18.2),
    "Kuwait": (18.0, 17.5),
    "Qatar": (18.0, None),          # Isha = 90 min
    "Singapore": (20.0, 18.0),
    "Tehran": (17.7, 14.0),         # Maghrib = 4.5 deg
    "Turkey": (18.0, 17.0),
}

ISHA_MINUTES = {"Makkah": 90, "Qatar": 90}

PRAYER_NAMES_AR = {
    "fajr": "الفجر",
    "sunrise": "الشروق",
    "dhuhr": "الظهر",
    "asr": "العصر",
    "maghrib": "المغرب",
    "isha": "العشاء",
    "midnight": "منتصف الليل",
}

PRAYER_NAMES_EN = {
    "fajr": "Fajr",
    "sunrise": "Sunrise",
    "dhuhr": "Dhuhr",
    "asr": "Asr",
    "maghrib": "Maghrib",
    "isha": "Isha",
    "midnight": "Midnight",
}

ORDER = ["fajr", "sunrise", "dhuhr", "asr", "maghrib", "isha"]


def _sin(d):
    return math.sin(d * DEG)


def _cos(d):
    return math.cos(d * DEG)


def _tan(d):
    return math.tan(d * DEG)


def _arcsin(x):
    return math.degrees(math.asin(x))


def _arccos(x):
    return math.degrees(math.acos(x))


def _arctan2(y, x):
    return math.degrees(math.atan2(y, x))


def _arccot(x):
    return math.degrees(math.atan2(1.0, x))


def _fix_angle(a):
    a = a - 360.0 * math.floor(a / 360.0)
    return a + 360.0 if a < 0 else a


def _fix_hour(a):
    a = a - 24.0 * math.floor(a / 24.0)
    return a + 24.0 if a < 0 else a


class PrayerTimes:
    """Compute prayer times for a date, coordinates and timezone."""

    def __init__(self, method="Egypt", asr="standard", maghrib_angle=None,
                 imsak_angle=18.0, imsak_minutes=10, dhuhr_minutes=0,
                 midnight="standard"):
        if method not in METHODS:
            raise ValueError("unknown method: %s" % method)
        if asr not in ("standard", "hanafi"):
            raise ValueError("asr must be 'standard' or 'hanafi'")
        self.method = method
        self.fajr_angle, self.isha_angle = METHODS[method]
        self.isha_minutes = ISHA_MINUTES.get(method)
        self.asr_factor = 1.0 if asr == "standard" else 2.0
        self.maghrib_angle = maghrib_angle
        self.imsak_angle = imsak_angle
        self.imsak_minutes = imsak_minutes
        self.dhuhr_minutes = dhuhr_minutes
        self.midnight_mode = midnight

    # --- astronomy -------------------------------------------------------
    @staticmethod
    def julian(year, month, day):
        if month <= 2:
            year -= 1
            month += 12
        a = math.floor(year / 100)
        b = 2 - a + math.floor(a / 4)
        return (math.floor(365.25 * (year + 4716))
                + math.floor(30.6001 * (month + 1)) + day + b - 1524.5)

    def _sun_position(self, jd):
        d = jd - 2451545.0
        g = _fix_angle(357.529 + 0.98560028 * d)
        q = _fix_angle(280.459 + 0.98564736 * d)
        big_l = _fix_angle(q + 1.915 * _sin(g) + 0.020 * _sin(2 * g))
        e = 23.439 - 0.00000036 * d
        ra = _fix_hour(_arctan2(_cos(e) * _sin(big_l), _cos(big_l)) / 15.0)
        eqt = q / 15.0 - ra
        decl = _arcsin(_sin(e) * _sin(big_l))
        return decl, eqt

    def _mid_day(self, t):
        _, eqt = self._sun_position(self.jdate + t)
        return _fix_hour(12.0 - eqt)

    def _sun_angle_time(self, angle, t, direction="cw"):
        decl, _ = self._sun_position(self.jdate + t)
        noon = self._mid_day(t)
        numerator = -_sin(angle) - _sin(decl) * _sin(self.lat)
        denominator = _cos(decl) * _cos(self.lat)
        ratio = numerator / denominator
        if ratio > 1.0 or ratio < -1.0:
            return float("nan")
        t2 = _arccos(ratio) / 15.0
        return noon + (-t2 if direction == "ccw" else t2)

    def _asr_time(self, t):
        decl, _ = self._sun_position(self.jdate + t)
        angle = -_arccot(self.asr_factor + _tan(abs(self.lat - decl)))
        return self._sun_angle_time(angle, t)

    @staticmethod
    def _rise_set_angle(elevation=0.0):
        return 0.833 + 0.0347 * math.sqrt(max(elevation, 0.0))

    # --- public ----------------------------------------------------------
    def compute(self, date, lat, lng, tz, elevation=0.0):
        """Return {prayer: 'HH:MM'} plus 'midnight'. tz in hours east of UTC."""
        self.lat = lat
        self.lng = lng
        self.tz = tz
        self.jdate = self.julian(date.year, date.month, date.day) - lng / (15.0 * 24.0)
        rise_set = self._rise_set_angle(elevation)

        times = {}
        times["fajr"] = self._sun_angle_time(self.fajr_angle, 5.0 / 24.0, "ccw")
        times["sunrise"] = self._sun_angle_time(rise_set, 6.0 / 24.0, "ccw")
        times["dhuhr"] = self._mid_day(12.0 / 24.0)
        times["asr"] = self._asr_time(13.0 / 24.0)
        times["sunset"] = self._sun_angle_time(rise_set, 18.0 / 24.0, "cw")
        if self.maghrib_angle is not None:
            times["maghrib"] = self._sun_angle_time(self.maghrib_angle, 18.0 / 24.0, "cw")
        else:
            times["maghrib"] = times["sunset"]
        if self.isha_angle is not None:
            times["isha"] = self._sun_angle_time(self.isha_angle, 18.0 / 24.0, "cw")
        else:
            times["isha"] = times["sunset"] + self.isha_minutes / 60.0

        # timezone adjustment, then the small offsets some methods define
        for key in list(times):
            times[key] += self.tz - lng / 15.0
        times["dhuhr"] += self.dhuhr_minutes / 60.0
        times["imsak"] = times["fajr"] - self.imsak_minutes / 60.0

        if self.midnight_mode == "jafari":
            times["midnight"] = times["sunset"] + (times["fajr"] - times["sunset"]) / 2.0
        else:
            times["midnight"] = times["sunset"] + (times["fajr"] + 24.0 - times["sunset"]) / 2.0

        out = {}
        for key, value in times.items():
            out[key] = None if math.isnan(value) else self._fmt(value)
        out["_raw"] = {k: v for k, v in times.items() if not math.isnan(v)}
        return out

    @staticmethod
    def _fmt(hours):
        hours = _fix_hour(hours + 0.5 / 60.0)  # round to the nearest minute
        h = int(hours)
        m = int(round((hours - h) * 60))
        if m == 60:
            h, m = (h + 1) % 24, 0
        return "%02d:%02d" % (h, m)

    def next_prayer(self, now, lat, lng, tz):
        """Return (name, datetime) of the next prayer at or after `now`."""
        today = self.compute(now.date(), lat, lng, tz)
        candidates = []
        for name in ORDER:
            if name == "sunrise":
                continue
            value = today.get(name)
            if not value:
                continue
            h, m = (int(x) for x in value.split(":"))
            when = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if when >= now:
                candidates.append((name, when))
        if candidates:
            return min(candidates, key=lambda item: item[1])
        tomorrow = now.date() + datetime.timedelta(days=1)
        nxt = self.compute(tomorrow, lat, lng, tz)
        h, m = (int(x) for x in nxt["fajr"].split(":"))
        return "fajr", datetime.datetime.combine(tomorrow, datetime.time(h, m))
