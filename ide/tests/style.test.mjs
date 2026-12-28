// The colours of the panel are readable: WCAG 2.2, 1.4.3 (text, 4.5:1) and 1.4.11 (controls, 3:1).
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { PANEL_DIR } from "./support/server.mjs";

const css = fs.readFileSync(path.join(PANEL_DIR, "panel.css"), "utf8");
const palette = (selector) => {
  const block = css.slice(css.indexOf(`${selector} {`)).match(/\{([^}]*)\}/)[1];
  return Object.fromEntries([...block.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})/gi)].map((m) => [m[1], m[2]]));
};
const light = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
  .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0);
const contrast = (a, b) => {
  const [hi, lo] = [light(a), light(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

const GROUNDS = ["bg", "raised", "sunken"];
const TEXT = [...["text", "soft", "link", "pass", "fail", "void"].flatMap((ink) => GROUNDS.map((g) => [ink, g])),
  ["on-go", "go"], ["halt", "bg"], ["text", "mark"], ["bg", "pass"], ["bg", "fail"]];
const CONTROLS = [["edge", "bg"], ["edge", "raised"], ["go", "bg"], ["link", "bg"], ["void", "bg"]];

for (const [name, selector] of [["dark", ".lab"], ["light", '.lab[data-theme="light"]']]) {
  test(`the ${name} colours can be read`, () => {
    const colours = palette(selector);
    for (const [pairs, least] of [[TEXT, 4.5], [CONTROLS, 3]]) {
      for (const [ink, ground] of pairs) {
        assert.ok(colours[ink] && colours[ground], `${ink} or ${ground} is missing`);
        const got = contrast(colours[ink], colours[ground]);
        assert.ok(got >= least, `${ink} on ${ground}: ${got.toFixed(2)}, needs ${least}`);
      }
    }
  });
}

test("no text is under 12 px", () => {
  for (const [, size] of css.matchAll(/font(?:-size)?:[^;]*?([\d.]+)px/g)) assert.ok(Number(size) >= 12, `${size}px`);
});
