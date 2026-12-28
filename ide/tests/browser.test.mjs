// The panel in a real browser, beside a picture of the editor: states, keyboard, reload.
// Needs Firefox (FIREFOX=/path/to/it) and Node 22 or later; nothing to install, no container.
import test, { before, after, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { startServer, recorded, fixture } from "./support/server.mjs";
import { startFirefox } from "./support/firefox.mjs";

let srv;
let page;
before(async () => { srv = await startServer(); page = await startFirefox({ scratch: process.env.TEST_SCRATCH }); });
after(async () => { await page?.close(); await srv?.close(); });

const text = (selector) => page.eval(`document.querySelector(${JSON.stringify(selector)})?.innerText ?? null`);
const shown = (selector) => page.eval(`!!document.querySelector(${JSON.stringify(selector)})?.offsetParent
  || getComputedStyle(document.querySelector(${JSON.stringify(selector)})).position === "fixed"
  && getComputedStyle(document.querySelector(${JSON.stringify(selector)})).display !== "none"`);
const press = (words) => page.eval(`[...document.querySelectorAll("#lab-panel .lab-act")]
  .find((b) => b.offsetParent && b.textContent.includes(${JSON.stringify(words)})).click()`);
const focus = () => page.eval("document.activeElement.id || document.activeElement.className || document.activeElement.tagName");
const IDLE = 'document.querySelector("#lab-run")?.dataset.does === "run"';
const BUSY = 'document.querySelector("#lab-run")?.dataset.does === "stop"';
const LOADED = `${IDLE} && document.querySelector("#lab-task .lab-doc")`;
const headline = () => text("#lab-panel .lab-state strong");

async function open(settings = {}) {
  await page.goto(srv.url);
  await page.eval("localStorage.clear()");
  Object.assign(srv.state, { output: {}, run: null, attachable: true, spec: { "problem.md": fixture("problem.md"), "hints.md": fixture("hints.md") } }, settings);
  srv.state.requests.length = 0;
  page.errors.length = 0;
  await page.goto(srv.url);
  await page.until(LOADED);
  await new Promise((r) => setTimeout(r, 100));
}
async function run(settings) {
  srv.state.run = { lineDelay: 100, ...settings };
  await page.click("#lab-run");
  await page.until(BUSY);
  if (!settings.hold) await page.until(IDLE);
}
const recordedRun = (name, exit) => ({ lines: ["building"], lineDelay: 200, output: recorded(name), exit });

beforeEach(async () => { srv.finish(1); await page.size(1440, 900); });

test("the first visit shows the task and says what Run does", async () => {
  await open();
  assert.equal(await headline(), "Not run yet");
  assert.ok(await shown("#lab-task"));
  assert.match(await text("#lab-task h1"), /TurnKeeper/);
  assert.match(await text("#lab-panel .lab-state small"), /Run builds/);
  assert.equal(await shown("#lab-rail"), false, "the folded rail must not lie over the open panel");
});

test("the panel takes its width from the editor and never covers it", async () => {
  await open();
  const at = () => page.eval('[innerWidth, document.querySelector("#lab-panel").getBoundingClientRect().left, document.documentElement.scrollWidth]');
  const [inner, left, whole] = await at();
  assert.equal(inner, left);
  assert.equal(whole, 1440);
  await page.click("#lab-close");
  assert.equal(await page.eval("innerWidth"), 1440 - 48);
  assert.equal(await focus(), "lab-open");
});

test("a failed run opens the first failed check with its reason, and leads to the log, the task and the hint", async () => {
  await open();
  await run(recordedRun("fail", 1));
  assert.equal(await headline(), "2 of 14 checks failed");
  assert.match(await text("#lab-results .lab-check"), /What asks nothing of you draws nothing[\s\S]*you sent a token to 6/);
  await press("bus.log at 356281");
  await page.until('document.querySelector("#lab-results .hit")');
  assert.match(await text("#lab-results .hit"), /^356281 RX 55/);
  await press("See it in the task");
  assert.match(await text("#lab-task .lab-aim"), /R8/);
  await press("Back to the check");
  assert.ok(await shown("#lab-results"));
  await press("1 hint");
  assert.match(await text("#lab-hints"), /Hints for: What asks nothing/);
  assert.equal(await page.eval('document.querySelectorAll("#lab-hints details[open]").length'), 0, "a hint opens only when asked");
});

test("void, passed, second level, build failure and a stop by the harness each say what they are", async () => {
  await open();
  for (const [name, exit, words, more] of [
    ["void", 3, "This run does not count", /neither passed nor failed[\s\S]*Copy details/],
    ["pass", 0, "All 14 checks passed", /32 of 32 points/],
    ["level2", 1, "12 of 21 checks failed", /Level 2/],
    ["build-failed", 1, "The build failed", /first error[\s\S]*tk_frame\.c:31:17: error/],
    ["stopped-early", 1, "1 of 14 checks failed, 11 not run", /Not run \(11\)/]]) {
    await run(recordedRun(name, exit));
    assert.equal(await headline(), words);
    assert.match(await text("#lab-results"), more);
    assert.equal(await page.eval('(() => { const p = document.querySelector("#lab-results"); return p.scrollWidth - p.clientWidth; })()'), 0, `${name} is too wide`);
  }
});

test("changes are counted from the last run that was judged, not from a failed build", async () => {
  await open();
  await run(recordedRun("fail", 1));
  await run(recordedRun("build-failed", 1));
  assert.doesNotMatch(await text("#lab-results"), /Since the last/);
  await run(recordedRun("pass", 0));
  assert.match(await text("#lab-results"), /Since the last judged run\s+Now passes: What asks nothing[^;]*; You send only/);
});

test("a run that leaves no result does not show the result of an earlier one", async () => {
  await open({ output: recorded("pass") });
  assert.equal(await headline(), "All 14 checks passed");
  await run({ lines: ["Error response from daemon: no such image"], exit: 125 });
  assert.equal(await headline(), "This run left no result");
  assert.match(await text("#lab-results"), /exit code 125[\s\S]*no such image/);
  assert.doesNotMatch(await text("#lab-results"), /checks passed/);
});

test("a scenario that writes only a report and [PASS] lines still gets its checks", async () => {
  await open();
  await run({ lines: ["[PASS] Boot message", "[FAIL] LED cycle output missing"], output: { "report.html": "<p>new</p>" }, exit: 1 });
  assert.equal(await headline(), "1 of 2 checks failed");
  assert.match(await text("#lab-results"), /LED cycle output missing[\s\S]*Full report/);
});

test("a reload during a run joins it, with its output and its clock", async () => {
  await open();
  await run({ lines: ["line one", "line two"], hold: true });
  await new Promise((r) => setTimeout(r, 1200));
  await page.goto(srv.url);
  await page.until(BUSY);
  await page.until('document.querySelector("#lab-latest")?.textContent === "line two"');
  assert.match(await text("#lab-panel .lab-state small"), /^0:0[1-9]/);
  srv.state.output = recorded("fail");
  srv.finish(1);
  await page.until(IDLE);
  assert.equal(await headline(), "2 of 14 checks failed");
  assert.equal(srv.state.requests.filter((r) => r === "POST /api/run").length, 1);
});

test("Stop ends the run, which then says nothing about the code", async () => {
  await open({ output: recorded("pass") });
  await run({ lines: ["building"], hold: true });
  await new Promise((r) => setTimeout(r, 700));
  await page.click("#lab-run");
  await page.until(IDLE);
  assert.equal(await headline(), "Stopped, no result");
  assert.ok(srv.state.requests.includes("POST /api/stop"));
});

test("the reader who chose a tab during the run is not moved", async () => {
  await open();
  await run({ lines: ["building"], hold: true });
  await page.click("#lab-tab-log");
  srv.state.output = recorded("fail");
  srv.finish(1);
  await page.until(IDLE);
  await page.until('document.querySelector("#lab-tab-results .lab-new")');
  assert.ok(await shown("#lab-log"));
});

test("everything can be done from the keyboard", async () => {
  await open();
  await page.eval('document.querySelector("textarea, [tabindex], a, button").focus()');
  await page.press("Control", "Alt", "j");
  assert.equal(await focus(), "lab-tab-task");
  await page.press("ArrowRight");
  assert.equal(await focus(), "lab-tab-results");
  await page.press("End");
  assert.equal(await focus(), "lab-tab-log");
  await page.press("Home");
  assert.ok(await shown("#lab-task"));
  srv.state.run = recordedRun("fail", 1);
  await page.press("Control", "Alt", "r");
  await page.until('/checks failed/.test(document.querySelector("#lab-panel .lab-state strong").textContent)');
  assert.match(await page.eval('document.querySelector("[role=status]").textContent'), /2 of 14 checks failed\. Start with: What asks nothing/);
  await page.eval('document.querySelector("#lab-splitter").focus()');
  const width = () => page.eval('document.querySelector("#lab-panel").offsetWidth');
  const was = await width();
  await page.press("ArrowLeft");
  assert.equal(await width(), was + 20);
  await page.press("Control", "Alt", "j");
  assert.equal(await page.eval('document.querySelector("#lab-panel").contains(document.activeElement)'), false);
});

test("in a narrow window the panel and the editor take turns", async () => {
  await page.size(700, 800);
  await open({ output: recorded("fail") });
  assert.equal(await shown("#lab-panel"), false);
  assert.match(await text("#lab-rail"), /2 of 14 checks failed/);
  await page.click("#lab-open");
  assert.equal(await page.eval('document.querySelector("#lab-panel").offsetWidth'), 700);
  await page.click("#lab-close");
  assert.equal(await shown("#lab-panel"), false);
});

test("a statement cannot run anything, and the page asks no other machine", async () => {
  await open({ spec: { "problem.md": '# T\n<img src=x onerror="window.ran=1"><script>window.ran=2</script>\n[a](javascript:window.ran=3)\n\n<iframe srcdoc="<script>parent.ran=4</script>"></iframe>' } });
  await new Promise((r) => setTimeout(r, 200));
  assert.equal(await page.eval("window.ran ?? null"), null);
  assert.equal(await page.eval('document.querySelectorAll("#lab-task :is(iframe, script, [onerror], a[href^=javascript])").length'), 0);
  assert.deepEqual(await page.eval('performance.getEntriesByType("resource").map((e) => new URL(e.name).origin).filter((o) => o !== location.origin)'), []);
  assert.equal(await shown("#lab-tab-hints"), false, "no hints.md, no tab");
});

test("no error was thrown", () => assert.deepEqual(page.errors, []));
