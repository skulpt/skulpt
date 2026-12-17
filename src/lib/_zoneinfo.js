function $builtinmodule() {
    const { func, pyCheckArgsLen, int_: pyInt, str, tuple, none, NotImplementedError } = Sk.builtin;

    function zoneNames() {
        pyCheckArgsLen("zone_names", arguments.length, 0, 0);
        if (typeof Intl.supportedValuesOf !== "function") {
            throw new NotImplementedError("Listing time zones requires Intl.supportedValuesOf");
        }
        return Sk.ffi.remapToPy(Intl.supportedValuesOf("timeZone"));
    }

    function loadZone(key) {
        pyCheckArgsLen("load_zone", arguments.length, 1, 1);
        Sk.builtin.pyCheckType("key", "str", Sk.builtin.checkString(key));
        const timeZone = key.toString();
        // Intl also accepts numeric offsets and legacy abbreviations such as
        // PST. Only these three-letter identifiers exist in the IANA database.
        if (/^[+-]/.test(timeZone) || (timeZone.length === 3 &&
            !/^(CET|EET|EST|GMT|HST|MET|MST|PRC|ROC|ROK|UCT|UTC|WET)$/.test(timeZone))) {
            return none.none$;
        }
        let offsetFormatter;
        try {
            offsetFormatter = new Intl.DateTimeFormat("en-US", { timeZone, timeZoneName: "longOffset" });
        } catch (err) {
            if (err instanceof RangeError) {
                return none.none$;
            }
            throw err;
        }
        const nameFormatter = new Intl.DateTimeFormat("en-US", { timeZone, timeZoneName: "short" });

        function zonePart(formatter, timestamp) {
            return formatter.formatToParts(Sk.misceval.asIndexOrThrow(timestamp) * 1000).find(part => part.type === "timeZoneName").value;
        }

        function offset(timestamp) {
            pyCheckArgsLen("offset", arguments.length, 1, 1);
            // longOffset gives GMT or GMT±HH:MM[:SS], including historical offsets.
            const value = zonePart(offsetFormatter, timestamp);
            if (value === "GMT") {
                return new pyInt(0);
            }
            const [hours, minutes, seconds = 0] = value.slice(4).split(":").map(Number);
            return new pyInt((value[3] === "-" ? -1 : 1) * (hours * 3600 + minutes * 60 + seconds));
        }

        function name(timestamp) {
            pyCheckArgsLen("name", arguments.length, 1, 1);
            return new str(zonePart(nameFormatter, timestamp));
        }

        return new tuple([new func(offset), new func(name), new str(offsetFormatter.resolvedOptions().timeZone)]);
    }

    return {
        __name__: new str("_zoneinfo"),
        zone_names: new func(zoneNames),
        load_zone: new func(loadZone),
    };
}
