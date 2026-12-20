const assert = require("assert");
const fs = require("fs");
require("../support/run/require-skulpt").requireSkulpt(false);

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
