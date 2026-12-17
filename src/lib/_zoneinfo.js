function $builtinmodule() {
    const { func, int_: pyInt, str, tuple, none, NotImplementedError } = Sk.builtin;

    function zoneNames() {
        if (typeof Intl.supportedValuesOf !== "function") {
            throw new NotImplementedError("Listing time zones requires Intl.supportedValuesOf");
        }
        return Sk.ffi.remapToPy(Intl.supportedValuesOf("timeZone"));
    }

    function loadZone(key) {
        const timeZone = key.toString();
        let offsets;
        try {
            offsets = new Intl.DateTimeFormat("en-US", { timeZone, timeZoneName: "longOffset" });
        } catch (err) {
            if (err instanceof RangeError) {
                return none.none$;
            }
            throw err;
        }
        const names = new Intl.DateTimeFormat("en-US", { timeZone, timeZoneName: "short" });

        function zonePart(formatter, timestamp) {
            return formatter.formatToParts(timestamp.v * 1000).find(part => part.type === "timeZoneName").value;
        }

        function offset(timestamp) {
            // longOffset gives GMT or GMT±HH:MM[:SS], including historical offsets.
            const value = zonePart(offsets, timestamp);
            if (value === "GMT") {
                return new pyInt(0);
            }
            const [hours, minutes, seconds = 0] = value.slice(4).split(":").map(Number);
            return new pyInt((value[3] === "-" ? -1 : 1) * (hours * 3600 + minutes * 60 + seconds));
        }

        function name(timestamp) {
            return new str(zonePart(names, timestamp));
        }

        return new tuple([new func(offset), new func(name), new str(offsets.resolvedOptions().timeZone)]);
    }

    return {
        __name__: new str("_zoneinfo"),
        zone_names: new func(zoneNames),
        load_zone: new func(loadZone),
    };
}
