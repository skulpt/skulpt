const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

const rootDir = path.resolve(__dirname, "..", "..");
const distDir = path.join(rootDir, "dist");
const devOutputDir = path.join(rootDir, "support", "tmp", "release-dev");
const webpackBin = require.resolve("webpack/bin/webpack.js");

const EXPECTED_DIST_FILES = [
    "debugger.js",
    "skulpt-stdlib.js",
    "skulpt.js",
    "skulpt.js.map",
    "skulpt.min.js",
    "skulpt.min.js.gz",
    "skulpt.min.js.map",
];

function runNode(...args) {
    const result = spawnSync(process.execPath, args, {
        cwd: rootDir,
        stdio: "inherit",
    });
    if (result.error) {
        throw result.error;
    }
    if (result.status !== 0) {
        process.exit(result.status || 1);
    }
}

function main() {
    runNode("support/build/wrapmodules.js", "internal");
    runNode(webpackBin, "--mode", "production");
    runNode("support/build/wrapmodules.js", "builtin");

    // Build the dev bundle in a temp dir because webpack's CleanWebpackPlugin wipes dist/.
    fs.rmSync(devOutputDir, { recursive: true, force: true });
    try {
        runNode(webpackBin, "--mode", "development", "--output-path", devOutputDir);
        for (const filename of ["skulpt.js", "skulpt.js.map"]) {
            fs.copyFileSync(
                path.join(devOutputDir, filename),
                path.join(distDir, filename)
            );
        }
    } finally {
        fs.rmSync(devOutputDir, { recursive: true, force: true });
    }

    const actualFiles = fs.readdirSync(distDir).sort();
    if (JSON.stringify(actualFiles) !== JSON.stringify(EXPECTED_DIST_FILES)) {
        console.error(
            "Unexpected dist/ contents for release.\nExpected: " +
            EXPECTED_DIST_FILES.join(", ") +
            "\nActual:   " +
            actualFiles.join(", ")
        );
        process.exit(1);
    }
}

module.exports = {
    EXPECTED_DIST_FILES,
};

if (require.main === module) {
    main();
}
