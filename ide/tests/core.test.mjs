// node --test ide/tests/core.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import * as core from "../panel/core.js";
import { fixture } from "./support/server.mjs";

const doc = (name) => JSON.parse(fixture(`${name}/results.json`));
const read = (name) => core.readResults(doc(name));
const none = { results: null, report: null };

test("the event stream survives any cut", () => {
  const whole = "event: info\ndata: $ go\n\n: still running\n\nevent: line\ndata: a: b  \n\nevent: done\r\ndata: 3\r\n\r\n";
  for (let size = 1; size < whole.length; size += 1) {
    const stream = new core.EventStream();
    const events = [];
    for (let i = 0; i < whole.length; i += size) events.push(...stream.push(whole.slice(i, i + size)));
    if (events.length !== 3 && size === 1) assert.fail(JSON.stringify(events));
    assert.deepEqual(events.map((e) => [e.event, e.data]), [["info", "$ go"], ["line", "a: b  "], ["done", "3"]]);
  }
});

test("each recorded run gets its own end and headline", () => {
  const said = Object.fromEntries(["pass", "fail", "level2", "stopped-early", "void", "build-failed"]
    .map((n) => [n, [read(n).end, core.headline(read(n)), read(n).level]]));
  assert.deepEqual(said, {
    pass: ["pass", "All 14 checks passed", "1"],
    fail: ["fail", "2 of 14 checks failed", "1"],
    level2: ["fail", "12 of 21 checks failed", "2"],
    "stopped-early": ["fail", "1 of 14 checks failed, 11 not run", "1"],
    void: ["void", "This run does not count", "1"],
    "build-failed": ["build", "The build failed", "1"],
  });
});

test("not run and not judged are neither passed nor failed", () => {
  assert.equal(core.count(read("stopped-early"), "not-run"), 11);
  assert.equal(core.count(read("void"), "not-judged"), 10);
  assert.equal(core.failures(read("void")).length, 0);
});

test("a reason is not repeated as the actual value or as evidence", () => {
  const [first] = core.failures(read("fail"));
  assert.equal(first.id, "ignores");
  assert.equal(first.actual, "");
  assert.deepEqual(first.evidence, []);
  assert.match(first.expected, /^no frame after/);
});

test("the first required failure comes first", () => {
  const result = core.readResults({ checks: [{ id: "a", passed: false, required: false }, { id: "b", passed: true },
    { id: "c", passed: false }, { id: "d", passed: false }] });
  assert.deepEqual(core.failures(result).map((c) => c.id), ["c", "a", "d"]);
});

test("older documents without void and verdict, and broken ones", () => {
  const old = doc("pass");
  delete old.void; delete old.verdict; delete old.run_id; delete old.task;
  assert.equal(core.readResults(old).end, "pass");
  const bare = core.readResults({ checks: [{ name: "Boot", passed: false }] });
  assert.deepEqual([bare.end, bare.checks[0].title, bare.checks[0].id], ["fail", "Boot", "check-1"]);
  for (const bad of [null, 3, [], {}, { checks: "x" }]) assert.equal(core.readResults(bad), null);
  assert.equal(core.readResults({ checks: [null, 4] }).checks.length, 0);
});

test("a run that wrote no new result never shows the old one", () => {
  const old = { results: fixture("pass/results.json"), report: "old" };
  const end = (o) => core.endOfRun({ before: old, after: old, lines: [], exitCode: 2, stopped: false, ...o });
  assert.equal(end({}).end, "none");
  assert.equal(end({ stopped: true, exitCode: -15 }).end, "stopped");
  const build = end({ lines: ["main.c:3:1: error: expected ';'", "make: *** Error 2"] });
  assert.deepEqual([build.end, build.buildErrors], ["build", ["main.c:3:1: error: expected ';'"]]);
  assert.equal(end({ after: { results: "{\"checks\": [", report: "old" } }).end, "none");
});

test("a new result is this run's, whatever the exit code", () => {
  const after = { results: fixture("void/results.json"), report: "new" };
  assert.equal(core.endOfRun({ before: none, after, lines: [], exitCode: 1, stopped: false }).end, "void");
});

test("scenarios without results.json: the log's lines and the exit code", () => {
  const lines = ["[PASS] Boot message", "[FAIL] LED: 3 cycles, not 5", "=== Report ===", "[PASS] Boot message", "[FAIL] LED"];
  const end = (exitCode, more = {}) => core.endOfRun({ before: none, after: none, lines, exitCode, stopped: false, ...more });
  assert.deepEqual(end(1).checks.map((c) => [c.title, c.state, c.reason]),
    [["Boot message", "pass", ""], ["LED", "fail", "3 cycles, not 5"]]);
  assert.deepEqual([end(1).end, end(3).end, end(0).end], ["fail", "void", "pass"]);
  const report = { results: null, report: "new" };
  assert.equal(end(0, { lines: [], after: report }).end, "pass");
  assert.equal(end(137, { lines: [], after: report }).end, "none");
});

test("changes since the last run", () => {
  const before = core.statesOf(read("fail"));
  const { fixed, broken } = core.changes(before, read("pass"));
  assert.deepEqual([fixed.map((c) => c.id), broken], [["ignores", "turn"], []]);
  assert.equal(core.changes(null, read("pass")), null);
});

test("places in logs", () => {
  const names = (s) => core.logPlaces(s).map(core.placeName);
  assert.deepEqual(names("you sent a token to 6 at bus.log 356281: the frame before it (ending at bus.log 356270). Look at bus.log 356281."),
    ["bus.log at 356281", "bus.log at 356270"]);
  assert.deepEqual(names("uart.log line 1 at 153805 us 'T=123'"), ["uart.log, line 1"]);
  assert.deepEqual(names("wrong pattern is 801183 us. Look at motor.log."), ["motor.log"]);
  assert.deepEqual(names("nothing (bus.log up to 26000000)"), ["bus.log"]);
  assert.deepEqual(names("see /etc/x.log and tests/y.txt, 5 ms"), []);
});

test("the excerpt around a place", () => {
  const log = fixture("fail/bus.log");
  const near = core.excerpt(log, { file: "bus.log", at: "356281" });
  assert.ok(near.found);
  assert.match(near.lines.find((l) => l.hit).text, /^356281 RX/);
  assert.equal(near.lines.length, 13);
  assert.match(core.excerpt(log, { at: "356200" }).lines.find((l) => l.hit).text, /^356/); // the next line in time
  assert.equal(core.excerpt("a\nb\nc\n", { line: 2 }, 0).lines[0].text, "b");
  const lost = core.excerpt("a\nb\n", { line: 9 });
  assert.deepEqual([lost.found, lost.lines.length], [false, 2]);
});

test("hints and the checks they name", () => {
  const hints = core.readHints(fixture("hints.md"));
  assert.equal(hints.length, 10);
  assert.deepEqual([hints[0].title, hints[0].checks], ["Hint 1", []]);
  assert.deepEqual(hints[7].checks, ["token", "outbox", "one-frame"]);
  assert.deepEqual(core.readHints("# Only a title\n\ntext"), []);
});

test("times", () => {
  assert.deepEqual([0, 9.4, 114, 3725].map(core.clock), ["0:00", "0:09", "1:54", "1:02:05"]);
  assert.equal(core.when("nonsense"), "");
  assert.ok(core.when("2026-05-01 10:00:00", new Date("2026-05-02")).includes("1"));
});

test("the listing of the output folder", () => {
  assert.deepEqual(core.listing('<a href="../">../</a><a href="report.html">r</a> <a href="bus.log">bus.log</a> <a href="sub/">sub</a>'),
    ["bus.log"]);
});
