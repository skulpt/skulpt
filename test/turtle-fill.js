// Record the outline that end_fill() draws over the filled polygon.
const assert = require("assert");
const fs = require("fs");
require("../support/run/require-skulpt").requireSkulpt(false);

const strokes = [];
global.window = {};
global.Image = class {};
global.document = {
    createElement() {
        const canvas = { style: { setProperty() {} } };
        const context = {
            canvas,
            save() {}, restore() {}, setTransform() {}, clearRect() {},
            scale() {}, translate() {}, beginPath() {}, closePath() {},
            moveTo(x, y) { this.start = [x, y]; },
            lineTo(x, y) { this.end = [x, y]; },
            fill() { this.filled = true; },
            stroke() {
                if (this.filled) {
                    strokes.push([this.start, this.end, this.strokeStyle, this.lineWidth]);
                }
            },
        };
        canvas.getContext = () => context;
        return canvas;
    },
};
Sk.TurtleGraphics = {
    target: { hasAttribute: () => true, appendChild() {} },
    animate: false,
};
Sk.configure({ read: (file) => fs.readFileSync(file, "utf8"), __future__: Sk.python3 });

const source = `
from turtle import *
hideturtle()
speed(0)
begin_fill()
penup()
goto(-10, -10)
pendown()
pencolor("red")
pensize(2)
goto(10, -10)
pencolor("blue")
pensize(4)
goto(10, 10)
penup()
goto(-10, 10)
pendown()
goto(-10, -10)
end_fill()
`;

Sk.misceval.asyncToPromise(() => Sk.importMainWithBody("turtle_fill", false, source, true))
    .then(() => {
        assert.deepStrictEqual(strokes, [
            [[-10, -10], [10, -10], "red", 2],
            [[10, -10], [10, 10], "blue", 4],
            [[-10, 10], [-10, -10], "blue", 4],
        ]);
    })
    .catch((error) => {
        console.error(error);
        process.exitCode = 1;
    });
