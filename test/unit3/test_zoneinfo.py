"""Adapted from CPython Lib/test/test_zoneinfo/test_zoneinfo.py.

Use the host's Intl database instead of loading TZif fixtures. Intl short
names are locale-dependent, so only compare exact abbreviations for UTC.
"""
import sys
import unittest
import zoneinfo
from datetime import datetime, date, time, timedelta, timezone
from zoneinfo import ZoneInfo

ZERO = timedelta(0)


class ZoneInfoTest(unittest.TestCase):
    def setUp(self):
        ZoneInfo.clear_cache()

    def zones(self):
        return ("America/Los_Angeles", "Australia/Sydney", "Europe/London")

    def test_key_attribute(self):
        key = "America/Los_Angeles"
        for constructor in (ZoneInfo, ZoneInfo.no_cache):
            zi = constructor(key)
            self.assertEqual(zi.key, key)
            self.assertEqual(str(zi), key)
            self.assertIn("ZoneInfo", repr(zi))
            with self.assertRaises(AttributeError):
                zi.key = "Some/Value"

    def test_bad_keys(self):
        bad_keys = [
            "Eurasia/Badzone",  # Plausible but does not exist
            "BZQ",
            # Intl also accepts these non-IANA identifiers.
            "PST", "CST", "IST", "+02:00",
            "America.Los_Angeles",
            "🇨🇦",  # Non-ascii
            "Europe",  # Is a directory, see issue gh-85702
        ]

        for bad_key in bad_keys:
            with self.assertRaises(zoneinfo.ZoneInfoNotFoundError):
                ZoneInfo(bad_key)

    # CPython's file and search path tests require TZif filesystem access.
    @unittest.skipUnless(sys.implementation.name == "skulpt", "Skulpt only")
    def test_skulpt_filesystem_guards(self):
        with self.assertRaises(NotImplementedError):
            ZoneInfo.from_file(None)
        with self.assertRaises(NotImplementedError):
            zoneinfo.reset_tzpath(["/usr/share/zoneinfo"])

    def test_bad_keys_paths(self):
        bad_keys = [
            "/America/Los_Angeles",  # Absolute path
            "America/Los_Angeles/",  # Trailing slash - not normalized
            "../zoneinfo/America/Los_Angeles",  # Traverses above TZPATH
            "America/../America/Los_Angeles",  # Not normalized
            "America/./Los_Angeles",
        ]

        for bad_key in bad_keys:
            with self.assertRaises(ValueError):
                ZoneInfo(bad_key)

    def test_fromutc_errors(self):
        key = next(iter(self.zones()))
        zone = ZoneInfo(key)

        bad_values = [
            (datetime(2019, 1, 1, tzinfo=timezone.utc), ValueError),
            (datetime(2019, 1, 1), ValueError),
            (date(2019, 1, 1), TypeError),
            (time(0), TypeError),
            (0, TypeError),
            ("2019-01-01", TypeError),
        ]

        for val, exc_type in bad_values:
            with self.subTest(val=val):
                with self.assertRaises(exc_type):
                    zone.fromutc(val)

    def test_utc(self):
        zi = ZoneInfo("UTC")
        dt = datetime(2020, 1, 1, tzinfo=zi)

        self.assertEqual(dt.utcoffset(), ZERO)
        self.assertEqual(dt.dst(), ZERO)
        self.assertEqual(dt.tzname(), "UTC")

    def test_time_fixed_offset(self):
        t = time(11, 15, 1, 34471, tzinfo=ZoneInfo("UTC"))
        self.assertEqual(t.tzname(), "UTC")
        self.assertEqual(t.utcoffset(), ZERO)
        self.assertEqual(t.dst(), ZERO)

    def test_time_variable_offset(self):
        # self.zones() only ever returns variable-offset zones
        for key in self.zones():
            zi = ZoneInfo(key)
            t = time(11, 15, 1, 34471, tzinfo=zi)

            with self.subTest(key=key):
                self.assertIs(t.tzname(), None)
                self.assertIs(t.utcoffset(), None)
                self.assertIs(t.dst(), None)

    def test_ephemeral_zones(self):
        self.assertIs(
            ZoneInfo("America/Los_Angeles"), ZoneInfo("America/Los_Angeles")
        )

    def test_strong_refs(self):
        tz0 = ZoneInfo("Australia/Sydney")
        tz1 = ZoneInfo("Australia/Sydney")

        self.assertIs(tz0, tz1)

    def test_no_cache(self):
        tz0 = ZoneInfo("Europe/Lisbon")
        tz1 = ZoneInfo.no_cache("Europe/Lisbon")

        self.assertIsNot(tz0, tz1)

    def test_clear_cache_explicit_none(self):
        la0 = ZoneInfo("America/Los_Angeles")
        ZoneInfo.clear_cache(only_keys=None)
        la1 = ZoneInfo("America/Los_Angeles")

        self.assertIsNot(la0, la1)

    def test_clear_cache_one_key(self):
        """Tests that you can clear a single key from the cache."""
        la0 = ZoneInfo("America/Los_Angeles")
        dub0 = ZoneInfo("Europe/Dublin")

        ZoneInfo.clear_cache(only_keys=["America/Los_Angeles"])

        la1 = ZoneInfo("America/Los_Angeles")
        dub1 = ZoneInfo("Europe/Dublin")

        self.assertIsNot(la0, la1)
        self.assertIs(dub0, dub1)


    def test_available_timezones(self):
        if sys.implementation.name == "skulpt" and not jseval("typeof Intl.supportedValuesOf === 'function'"):
            with self.assertRaises(NotImplementedError):
                zoneinfo.available_timezones()
            return
        zones = zoneinfo.available_timezones()
        self.assertIn("UTC", zones)
        self.assertIn("America/Los_Angeles", zones)

    def test_offset_across_year_boundary(self):
        # JS Date.UTC treats years 0-99 as 1900-1999. The local date can
        # also fall in 1 BC even though the UTC instant is in year 1.
        zone = ZoneInfo("Etc/GMT+5")
        self.assertEqual(datetime(1, 1, 1, tzinfo=zone).utcoffset(), timedelta(hours=-5))

    # ZoneDumpData examples from CPython. Each transition is expressed
    # in local time using the offset in effect just before the change.
    transitions = [
        ("America/Los_Angeles", datetime(2015, 3, 8, 2), -8, -7),
        ("America/Los_Angeles", datetime(2015, 11, 1, 2), -7, -8),
        ("America/Los_Angeles", datetime(2450, 3, 13, 2), -8, -7),
        ("America/Los_Angeles", datetime(2450, 11, 6, 2), -7, -8),
        ("Australia/Sydney", datetime(2012, 4, 1, 3), 11, 10),
        ("Australia/Sydney", datetime(2012, 10, 7, 2), 10, 11),
        ("Europe/Dublin", datetime(2016, 3, 27, 1), 0, 1),
        ("Europe/Dublin", datetime(2016, 10, 30, 2), 1, 0),
        ("Pacific/Kiritimati", datetime(1994, 12, 31), -10, 14),
    ]

    def test_folds_and_gaps(self):
        second = timedelta(seconds=1)
        for key, transition, old, new in self.transitions:
            before, after = timedelta(hours=old), timedelta(hours=new)
            start, end = sorted((transition, transition + after - before))
            zone = ZoneInfo(key)
            for fold, inside in [(0, before), (1, after)]:
                for wall, expected in [(start - second, before), (start, inside),
                                       (end - second, inside), (end, after)]:
                    dt = wall.replace(tzinfo=zone, fold=fold)
                    self.assertEqual(dt.utcoffset(), expected, (key, wall, fold))
                    reference = start - second if expected == before else end
                    self.assertEqual(dt.tzname(), reference.replace(tzinfo=zone).tzname())

    def test_folds_from_utc(self):
        second = timedelta(seconds=1)
        for key, transition, old, new in self.transitions:
            zone = ZoneInfo(key)
            utc = (transition - timedelta(hours=old)).replace(tzinfo=timezone.utc)
            before = (utc - second).astimezone(zone)
            after = utc.astimezone(zone)
            self.assertEqual(before.fold, 0)
            self.assertEqual(after.fold, int(old > new))
            self.assertEqual(after.utcoffset(), timedelta(hours=new))
            self.assertEqual(after.astimezone(timezone.utc), utc)

    def test_unambiguous(self):
        for key, month, offset, dst in [
            ("America/Los_Angeles", 1, -8, 0),
            ("America/Los_Angeles", 7, -7, 1),
            ("Australia/Sydney", 1, 11, 1),
            ("Europe/Dublin", 1, 0, -1),
            ("Asia/Kathmandu", 7, 5.75, 0),
        ]:
            dt = datetime(2020, month, 1, tzinfo=ZoneInfo(key))
            self.assertEqual(dt.utcoffset(), timedelta(hours=offset))
            self.assertEqual(dt.dst(), timedelta(hours=dst))
            self.assertTrue(dt.tzname())


if __name__ == "__main__":
    unittest.main()
