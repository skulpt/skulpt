// TZif files and POSIX footer rules for ZoneInfo.from_file.
// Based on CPython Lib/zoneinfo/{_common,_zoneinfo}.py.
function $builtinmodule() {
    const { ValueError, func, int_: pyInt, str, tuple } = Sk.builtin;

    function check(condition) {
        if (!condition) {
            throw new ValueError("Invalid TZif file");
        }
    }

    function clock(text, limit) {
        const match = /^([+-]?)(\d{1,3})(?::(\d\d)(?::(\d\d))?)?$/.exec(text);
        check(match);
        const [, sign, hours, minutes = 0, seconds = 0] = match;
        check(+hours <= limit && +minutes <= 59 && +seconds <= 59);
        return (sign === "-" ? -1 : 1) * (hours * 3600 + minutes * 60 + Number(seconds));
    }

    // A rule names a local date and time in the offset *before* the change.
    function transition(rule, offset) {
        const parts = rule.split("/");
        check(parts.length <= 2);
        const seconds = (parts.length === 2 ? clock(parts[1], 167) : 7200) - offset;
        const monthRule = /^M(\d\d?)\.(\d)\.(\d)$/.exec(parts[0]);
        if (monthRule) {
            const [, month, week, weekday] = monthRule.map(Number);
            check(month >= 1 && month <= 12 && week >= 1 && week <= 5 && weekday <= 6);
            return year => {
                const date = new Date(0);
                date.setUTCFullYear(year, month - 1, 1);
                const day = 1 + (weekday - date.getUTCDay() + 7) % 7 + (week - 1) * 7;
                date.setUTCDate(day);
                // Week 5 means the last occurrence in the month.
                if (date.getUTCMonth() !== month - 1) {
                    date.setUTCDate(date.getUTCDate() - 7);
                }
                return date.getTime() / 1000 + seconds;
            };
        }
        const julian = parts[0].startsWith("J");
        const day = Number(parts[0].slice(julian ? 1 : 0));
        check(/^J?\d{1,3}$/.test(parts[0]) && day >= Number(julian) && day <= 365);
        return year => {
            const date = new Date(0);
            // J1..J365 exclude February 29. Plain day numbers start at 0.
            if (julian && day >= 60) {
                date.setUTCFullYear(year, 2, day - 59);
            } else {
                date.setUTCFullYear(year, 0, day + (julian ? 0 : 1));
            }
            return date.getTime() / 1000 + seconds;
        };
    }

    function parseFooter(text) {
        const parts = text.split(",");
        const match = /^([a-zA-Z]+|<[a-zA-Z0-9+-]+>)([+\d:-]+)(?:([a-zA-Z]+|<[a-zA-Z0-9+-]+>)([+\d:-]+)?)?$/.exec(parts[0]);
        check(match && parts.length === (match[3] ? 3 : 1));
        // POSIX offsets are added to local time to get UTC.
        const standard = { name: match[1].replace(/[<>]/g, ""), offset: -clock(match[2], 24), dst: 0 };
        if (!match[3]) {
            return { fixed: standard, lookup: () => standard };
        }
        const offset = match[4] ? -clock(match[4], 24) : standard.offset + 3600;
        const daylight = { name: match[3].replace(/[<>]/g, ""), offset, dst: offset - standard.offset };
        const start = transition(parts[1], standard.offset);
        const end = transition(parts[2], daylight.offset);
        return {
            lookup(ts) {
                const year = new Date(ts * 1000).getUTCFullYear();
                // Local transition times can spill into an adjacent UTC year.
                // For permanent DST the previous end coincides with the new start.
                function latest(rule) {
                    let candidateYear = year + 1;
                    let instant = rule(candidateYear);
                    while (instant > ts) {
                        instant = rule(--candidateYear);
                    }
                    return instant;
                }
                return latest(start) >= latest(end) ? daylight : standard;
            },
        };
    }

    function readZone(bytes) {
        const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
        let pos = 0;

        function header(width) {
            check(pos + 44 <= bytes.length && view.getUint32(pos) === 0x545a6966); // TZif
            const version = bytes[pos + 4];
            // Version 1 uses a NUL byte. Later versions use ASCII digits.
            check((width === 4 && version === 0) || "234".includes(String.fromCharCode(version)));
            pos += 20;
            const counts = [];
            for (let i = 0; i < 6; i++, pos += 4) {
                counts.push(view.getUint32(pos));
            }
            const [utc, standard, leaps, times, types, chars] = counts;
            const end = pos + times * (width + 1) + types * 6 + chars + leaps * (width + 4) + standard + utc;
            check(end <= bytes.length && types <= 256);
            return { version, times, types, chars, end };
        }

        let block = header(4);
        let footer;
        if (block.version) {
            pos = block.end; // Skip the 32-bit compatibility block.
            block = header(8);
            check(bytes[block.end] === 10 && bytes.length >= block.end + 2 && bytes[bytes.length - 1] === 10);
            if (bytes.length > block.end + 2) {
                check(bytes.length - block.end <= 4096);
                footer = parseFooter(String.fromCharCode(...bytes.subarray(block.end + 1, -1)));
            }
        }

        const times = [];
        for (let i = 0; i < block.times; i++) {
            let time = view.getInt32(pos);
            pos += 4;
            if (block.version) {
                time = time * 4294967296 + view.getUint32(pos);
                pos += 4;
            }
            times.push(time);
        }
        const indices = bytes.subarray(pos, pos + block.times);
        pos += block.times;
        const names = pos + block.types * 6;
        const types = [];
        for (let i = 0; i < block.types; i++, pos += 6) {
            let namePos = names + bytes[pos + 5];
            let name = "";
            while (namePos < names + block.chars && bytes[namePos]) {
                name += String.fromCharCode(bytes[namePos++]);
            }
            check(namePos < names + block.chars);
            types.push({ offset: view.getInt32(pos), daylight: bytes[pos + 4], name, dst: 0 });
        }
        check(indices.every(index => index < types.length) && (types.length || footer));

        inferDst(types, indices);
        return zoneFunctions(times, indices, types, footer);
    }

    function inferDst(types, indices) {
        // TZif stores only a DST flag. Infer the saving from adjacent
        // standard offsets, as in CPython's _utcoff_to_dstoff.
        for (let i = 1; i < indices.length; i++) {
            const type = types[indices[i]];
            if (type.daylight && !type.dst) {
                for (const neighbor of [types[indices[i - 1]], types[indices[i + 1]]]) {
                    if (neighbor && !neighbor.daylight && neighbor.offset !== type.offset) {
                        type.dst = type.offset - neighbor.offset;
                        break;
                    }
                }
            }
        }
        for (const type of types) {
            if (type.daylight && !type.dst) {
                type.dst = 3600;
            }
        }
    }

    function zoneFunctions(times, indices, types, footer) {
        const initial = types.find(type => !type.daylight) || types[indices[0]] || types[0];
        const fixed = types.length <= 1 && (!footer || (footer.fixed &&
            (!initial || (footer.fixed.offset === initial.offset && footer.fixed.name === initial.name))));
        function lookup(ts) {
            if (footer && (!times.length || ts > times[times.length - 1])) {
                return footer.lookup(ts);
            }
            let lo = 0, hi = times.length;
            while (lo < hi) {
                const mid = Math.floor((lo + hi) / 2);
                if (times[mid] <= ts) {
                    lo = mid + 1;
                } else {
                    hi = mid;
                }
            }
            return lo ? types[indices[lo - 1]] : initial;
        }

        function field(key, cls) {
            return new func(function (timestamp) {
                Sk.builtin.pyCheckArgsLen(key, arguments.length, 1, 1);
                return new cls(lookup(Sk.misceval.asIndexOrThrow(timestamp))[key]);
            });
        }
        return new tuple([field("offset", pyInt), field("name", str), field("dst", pyInt), Sk.ffi.remapToPy(!!fixed)]);
    }

    const mod = { __name__: new str("_tzif") };
    Sk.abstr.setUpModuleMethods("_tzif", mod, {
        parse: {
            $meth(data) {
                Sk.builtin.pyCheckType("data", "bytes", Sk.builtin.checkBytes(data));
                return readZone(Sk.ffi.remapToJs(data));
            },
            $flags: { OneArg: true },
        },
    });
    return mod;
}
