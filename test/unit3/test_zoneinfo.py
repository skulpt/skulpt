"""Adapted from CPython Lib/test/test_zoneinfo/test_zoneinfo.py.

Use the host's Intl database instead of loading TZif fixtures. Intl short
names are locale-dependent, so only compare exact abbreviations for UTC.
"""
import io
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

    # Custom filesystem search paths are unavailable in the browser.
    @unittest.skipUnless(sys.implementation.name == "skulpt", "Skulpt only")
    def test_skulpt_filesystem_guards(self):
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


class ZoneInfoFileTest(unittest.TestCase):
    # Asia/Tokyo from CPython test_zoneinfo/data/zoneinfo_data.json,
    # decoded from base85 and decompressed so the test needs no lzma.
    tokyo = bytes.fromhex(
        "545a69663200000000000000000000000000000000000004000000040000000000000009"
        "000000040000000c80000000d73e0270d7ed59f0d8f8fa70d9cd3bf0db0700f0dbad1df0"
        "dce6e2f0dd8cfff003010201020102010200008303000000008ca0010400007e90000800"
        "007e9000084c4d54004a4454004a5354000000000100000001545a696632000000000000"
        "00000000000000000000000004000000040000000000000009000000040000000cffffff"
        "ff65c2a470ffffffffd73e0270ffffffffd7ed59f0ffffffffd8f8fa70ffffffffd9cd3b"
        "f0ffffffffdb0700f0ffffffffdbad1df0ffffffffdce6e2f0ffffffffdd8cfff0030102"
        "01020102010200008303000000008ca0010400007e90000800007e9000084c4d54004a44"
        "54004a53540000000001000000010a4a53542d390a"
    )

    def test_from_file(self):
        with io.BytesIO(self.tokyo) as f:
            zi = ZoneInfo.from_file(f, key="UTC")
            self.assertFalse(f.closed)
        self.assertEqual(zi.key, "UTC")
        self.assertIsNot(zi, ZoneInfo("UTC"))
        self.assertEqual(datetime(2020, 1, 1, tzinfo=zi).tzname(), "JST")
        self.assertEqual(ZoneInfo("UTC").tzname(None), "UTC")

    def test_tokyo(self):
        # ZoneDumpData._Asia_Tokyo. The autumn transition was at 25:00.
        zi = ZoneInfo.from_file(io.BytesIO(self.tokyo))
        self.assertIsNone(zi.key)
        self.assertEqual(str(zi), repr(zi))
        for fold, name, hours, dst in [(0, "JDT", 10, 1), (1, "JST", 9, 0)]:
            dt = datetime(1948, 9, 12, 0, 30, tzinfo=zi, fold=fold)
            self.assertEqual(dt.tzname(), name)
            self.assertEqual(dt.utcoffset(), timedelta(hours=hours))
            self.assertEqual(dt.dst(), timedelta(hours=dst))
            self.assertEqual(dt.astimezone(timezone.utc).astimezone(zi).fold, fold)

    def test_bad_zones(self):
        for data in [b"", b"AAAA3" + b" " * 15, self.tokyo[:-1]]:
            with self.assertRaises(ValueError):
                ZoneInfo.from_file(io.BytesIO(data))

    def zone_from_tzstr(self, rule):
        # CPython TZStrTest.populate_tzstr_header and zone_from_tzstr.
        header = b"TZif3" + b" " * 15 + b"\x00" * 24
        with io.BytesIO(header * 2) as f:
            f.seek(0, 2)
            f.write(b"\n" + rule.encode("ascii") + b"\n")
            f.seek(0)
            return ZoneInfo.from_file(f)

    def test_tzstr_from_utc(self):
        zone = self.zone_from_tzstr("IST-1GMT0,M10.5.0,M3.5.0/1")
        for hour, fold, name, dst in [(0, 0, "IST", 0), (1, 1, "GMT", -1)]:
            utc = datetime(2487, 10, 26, hour, 30, tzinfo=timezone.utc)
            local = utc.astimezone(zone)
            self.assertEqual(local.hour, 1)
            self.assertEqual(local.fold, fold)
            self.assertEqual(local.tzname(), name)
            self.assertEqual(local.dst(), timedelta(hours=dst))

    def test_tzstr_localized(self):
        zone = self.zone_from_tzstr("AEST-10AEDT,M10.1.0,M4.1.0/3")
        self.assertEqual(datetime(2040, 1, 1, tzinfo=zone).tzname(), "AEDT")
        self.assertEqual(datetime(2040, 7, 1, tzinfo=zone).tzname(), "AEST")

    def test_permanent_dst(self):
        # CPython TZStrTest models permanent DST with coincident transitions.
        zone = self.zone_from_tzstr("EST5EDT,0/0,J365/25")
        for year in (2019, 2020, 2400):
            dt = datetime(year, 1, 1, tzinfo=zone)
            self.assertEqual(dt.tzname(), "EDT")
            self.assertEqual(dt.utcoffset(), timedelta(hours=-4))
            self.assertEqual(dt.dst(), timedelta(hours=1))

    def test_invalid_tzstr(self):
        for rule in ["PST8PDT", "GMT0,M3.2.0,M11.1.0", "EST5EDT,M13.1.0,M11.1.0"]:
            with self.assertRaises(ValueError):
                self.zone_from_tzstr(rule)


if __name__ == "__main__":
    unittest.main()
