function $builtinmodule() {
    const { func, pyCheckArgsLen, int_: pyInt, str, tuple, none, NotImplementedError } = Sk.builtin;

    function zoneNames() {
        if (typeof Intl.supportedValuesOf !== "function") {
            throw new NotImplementedError("Listing time zones requires Intl.supportedValuesOf");
        }
        return Sk.ffi.remapToPy(Intl.supportedValuesOf("timeZone"));
    }

    function loadZone(key) {
        Sk.builtin.pyCheckType("key", "str", Sk.builtin.checkString(key));
        const timeZone = key.toString();
        // Intl also accepts numeric offsets and legacy abbreviations such as
        // PST. Only these three-letter identifiers exist in the IANA database.
        if (/^[+-]/.test(timeZone) || (timeZone.length === 3 &&
            !/^(CET|EET|EST|GMT|HST|MET|MST|PRC|ROC|ROK|UCT|UTC|WET)$/.test(timeZone))) {
            return none.none$;
        }
        let formatter;
        try {
            formatter = new Intl.DateTimeFormat("en-US", {
                timeZone, timeZoneName: "short", hourCycle: "h23",
                era: "short", year: "numeric", month: "numeric", day: "numeric",
                hour: "numeric", minute: "numeric", second: "numeric",
            });
        } catch (err) {
            if (err instanceof RangeError) {
                return none.none$;
            }
            throw err;
        }

        function offset(timestamp) {
            pyCheckArgsLen("offset", arguments.length, 1, 1);
            // Node 16 lacks longOffset. Read wall-clock fields and interpret
            // them as UTC to measure the difference from the actual instant.
            const seconds = Sk.misceval.asIndexOrThrow(timestamp);
            const parts = {};
            for (const { type, value } of formatter.formatToParts(seconds * 1000)) {
                parts[type] = value;
            }
            // setUTCFullYear avoids Date.UTC's special handling of years 0-99.
            const wall = new Date(0);
            const year = parts.era === "BC" ? 1 - parts.year : Number(parts.year);
            wall.setUTCFullYear(year, parts.month - 1, parts.day);
            wall.setUTCHours(parts.hour, parts.minute, parts.second);
            return new pyInt(wall.getTime() / 1000 - seconds);
        }

        function name(timestamp) {
            pyCheckArgsLen("name", arguments.length, 1, 1);
            const parts = formatter.formatToParts(Sk.misceval.asIndexOrThrow(timestamp) * 1000);
            return new str(parts.find(part => part.type === "timeZoneName").value);
        }

        return new tuple([new func(offset), new func(name), new str(formatter.resolvedOptions().timeZone)]);
    }

    const mod = { __name__: new str("_zoneinfo") };
    Sk.abstr.setUpModuleMethods("_zoneinfo", mod, {
        zone_names: { $meth: zoneNames, $flags: { NoArgs: true } },
        load_zone: { $meth: loadZone, $flags: { OneArg: true } },
    });
    return mod;
}
