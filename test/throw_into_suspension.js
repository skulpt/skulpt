const assert = require("assert");
const fs = require("fs");
require("../support/run/require-skulpt").requireSkulpt(false);

// A suspended read interrupted inside an optional import must not look like
// a missing file. Otherwise the module keeps its fallback even on a later retry.
Sk.configure({
    __future__: Sk.python3,
    read(file) {
        if (file === "./settings.py") {
            return "try:\n    import helper\nexcept ImportError:\n    helper = None\n";
        }
        if (file === "./helper.py") {
            return Sk.misceval.promiseToSuspension(Promise.resolve("value = 42\n"));
        }
        // Some hosts signal a missing candidate (e.g. settings.js) with IOError.
        throw new Sk.builtin.IOError("File not found: " + file);
    },
});
const load = () => Sk.importModule("settings", false, true);
const settings = new Sk.builtin.str("settings");
assert.throws(() => Sk.misceval.retryOptionalSuspensionOrThrow(load()), Sk.builtin.SuspensionError);
assert.strictEqual(Sk.sysmodules.quick$lookup(settings), undefined);
for (const stop of [new Sk.builtin.KeyboardInterrupt(), new Sk.builtin.SystemExit()]) {
    assert.throws(() => Sk.misceval.throwIntoSuspension(load(), stop), (e) => e === stop);
    assert.strictEqual(Sk.sysmodules.quick$lookup(settings), undefined);
}

// Interrupt an optional debugger pause. The host can still wait for cleanup.
const source = `import time
events = []
try:
    events.append("continued")
except KeyboardInterrupt:
    events.append("caught")
finally:
    time.sleep(0)
    events.append("cleaned")
`;
Sk.configure({
    __future__: Sk.python3,
    read: (file) => fs.readFileSync(file, "utf8"),
    debugging: true,
    breakpoints: (file, line) => file === "interrupt.py" && line === 4,
});

const paused = Sk.importMainWithBody("interrupt", false, source, true);
assert.strictEqual(paused.data.type, "Sk.debug");
assert.strictEqual(paused.optional, true);
const cleanup = Sk.misceval.throwIntoSuspension(paused, new Sk.builtin.KeyboardInterrupt());
assert.strictEqual(cleanup.data.type, "Sk.promise");
Sk.misceval.asyncToPromise(() => cleanup).then((module) => {
    assert.deepStrictEqual(Sk.ffi.remapToJs(module.$d.events), ["caught", "cleaned"]);
    console.log("Suspension interrupt test passed");
}).catch((error) => {
    console.error(error);
    process.exitCode = 1;
});
