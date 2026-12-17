"""IANA time zones from the host's Intl implementation."""
from datetime import datetime, timedelta, tzinfo
from _zoneinfo import load_zone, zone_names

__all__ = ["ZoneInfo", "ZoneInfoNotFoundError", "available_timezones",
           "TZPATH", "reset_tzpath", "InvalidTZPathWarning"]
TZPATH = ()
_EPOCH = datetime(1970, 1, 1).toordinal()
_DAY = 86400


class ZoneInfoNotFoundError(KeyError):
    pass


class InvalidTZPathWarning(Exception):
    pass


def reset_tzpath(to=None):
    if to:
        raise NotImplementedError("Skulpt uses Intl instead of filesystem time zones")


def available_timezones():
    # Intl lists primary identifiers, omitting aliases and UTC.
    return set(zone_names()) | {"UTC"}


def _timestamp(dt):
    return ((dt.toordinal() - _EPOCH) * _DAY
            + dt.hour * 3600 + dt.minute * 60 + dt.second)


class ZoneInfo(tzinfo):
    _cache = {}
    _file_dst = None

    def __new__(cls, key):
        cache = cls._cache.setdefault(cls, {})
        if key not in cache:
            cache[key] = cls.no_cache(key)
        return cache[key]

    @classmethod
    def no_cache(cls, key):
        if not isinstance(key, str):
            raise TypeError("ZoneInfo keys must be strings")
        if any(part in ("", ".", "..") for part in key.split("/")):
            raise ValueError("ZoneInfo keys must be normalized relative paths")
        zone = load_zone(key)
        if zone is None:
            raise ZoneInfoNotFoundError("No time zone found with key " + key)
        self = super().__new__(cls)
        self._key = key
        self._offset, self._name, self._canonical = zone
        return self

    @classmethod
    def clear_cache(cls, *, only_keys=None):
        if only_keys is None:
            cls._cache.pop(cls, None)
        else:
            cache = cls._cache.get(cls, {})
            for key in only_keys:
                cache.pop(key, None)

    @classmethod
    def from_file(cls, file_obj, key=None):
        from _tzif import parse
        self = super().__new__(cls)
        self._offset, self._name, self._file_dst, self._file_fixed = parse(file_obj.read())
        self._key = key
        self._file_repr = repr(file_obj)
        return self

    @property
    def key(self):
        return self._key

    def __str__(self):
        return self.key if self.key is not None else repr(self)

    def __repr__(self):
        if self.key is None:
            return f"{type(self).__name__}.from_file({self._file_repr})"
        return f"{type(self).__name__}(key={self.key!r})"

    def _resolve(self, wall):
        # Intl maps UTC to local time. Try the offsets on either side of a
        # possible transition to invert that mapping, even for a skipped day.
        ts = _timestamp(wall)
        before = self._offset(ts - _DAY)
        after = self._offset(ts + _DAY)
        if before == after:
            return before, ts - before
        offset_at_first = self._offset(ts - before)
        offset_at_second = self._offset(ts - after)
        if offset_at_first == offset_at_second:
            return offset_at_first, ts - offset_at_first
        # Both candidates work (fold) or neither does (gap).
        # In a gap the nominal UTC instant is on the opposite side of
        # the transition. Use the candidate with the right name instead.
        offset = after if wall.fold else before
        return offset, ts - (before if offset_at_first == offset else after)

    def _fixed(self):
        if self._file_dst is not None:
            return self._file_fixed
        return self._canonical in ("UTC", "GMT") or self._canonical.startswith("Etc/GMT")

    def utcoffset(self, dt):
        if dt is None:
            return timedelta(seconds=self._offset(0)) if self._fixed() else None
        offset, _ = self._resolve(dt)
        return timedelta(seconds=offset)

    def tzname(self, dt):
        if dt is None:
            return self._name(0) if self._fixed() else None
        _, timestamp = self._resolve(dt)
        return self._name(timestamp)

    def dst(self, dt):
        if dt is None:
            return timedelta(0) if self._fixed() else None
        if self._file_dst is not None:
            _, timestamp = self._resolve(dt)
            return timedelta(seconds=self._file_dst(timestamp))
        # Intl has no DST flag. Approximate standard time from winter and summer.
        jan = self._offset(_timestamp(datetime(dt.year, 1, 1)))
        jul = self._offset(_timestamp(datetime(dt.year, 7, 1)))
        standard = max(jan, jul) if self._canonical == "Europe/Dublin" else min(jan, jul)
        offset, _ = self._resolve(dt)
        return timedelta(seconds=offset - standard)

    def fromutc(self, dt):
        if not isinstance(dt, datetime):
            raise TypeError("fromutc() requires a datetime argument")
        if dt.tzinfo is not self:
            raise ValueError("dt.tzinfo is not self")
        ts = _timestamp(dt)
        offset = self._offset(ts)
        local = dt + timedelta(seconds=offset)
        # A repeated wall time also maps back to an earlier UTC instant.
        earlier = self._offset(ts - _DAY)
        if earlier > offset and self._offset(ts + offset - earlier) == earlier:
            return local.replace(fold=1)
        return local
