// What the panel knows about runs and results, without any page: everything here is tested in
// ide/tests/core.test.mjs.

const list = (value) => (Array.isArray(value) ? value : []);
const text = (value) => (value === null || value === undefined ? "" : String(value));
const number = (value) => (typeof value === "number" && Number.isFinite(value) ? value : null);

// ── The event stream of /api/run and /api/events ──────────────────

/** Feed it the pieces as they arrive; it returns the events that are complete. */
export class EventStream {
  #rest = "";

  push(piece) {
    this.#rest += piece;
    const blocks = this.#rest.replace(/\r\n/g, "\n").split("\n\n");
    this.#rest = blocks.pop();
    return blocks.flatMap((block) => {
      let event = null;
      const data = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
      }
      return event === null && !data.length ? [] : [{ event: event ?? "line", data: data.join("\n") }];
    });
  }
}

export function lineKind(line) {
  const tag = /^\[(PASS|FAIL|WARN|ERROR|INFO|NOT RUN|NOT JUDGED)\]/.exec(line)?.[1];
  if (tag) return { PASS: "pass", FAIL: "fail", ERROR: "fail", WARN: "warn" }[tag] ?? "info";
  if (/(^|\s)(fatal )?error:/.test(line)) return "fail";
  return line.startsWith("$ ") ? "info" : "";
}

// ── Results ───────────────────────────────────────────────────────

/** The parts of a reason; long lists of findings ("a; b; c") read better one under the other. */
export function reasonParts(reason) {
  const parts = reason.split("; ").filter((part) => part.trim());
  return reason.length > 160 && parts.length > 1 ? parts : [reason];
}

function readCheck(raw, index) {
  const reason = text(raw.detail);
  const expected = text(raw.expected);
  const actual = text(raw.actual);
  return {
    id: text(raw.id) || `check-${index + 1}`,
    title: text(raw.title) || text(raw.name) || text(raw.id) || `Check ${index + 1}`,
    state: raw.passed === true ? "pass" : raw.passed === false ? "fail" : raw.not_run ? "not-run" : "not-judged",
    required: raw.required !== false,
    reason,
    expected,
    actual: actual === reason ? "" : actual, // graders often repeat the reason here
    at: list(raw.at).filter((t) => number(t) !== null && t > 0),
    see: text(raw.see),
    hint: text(raw.hint),
    evidence: list(raw.evidence).map(text).filter((line) => line && line !== reason),
  };
}

export function levelOf(doc) {
  const level = doc.run?.level ?? /^level-(\d+)$/.exec(text(doc.scenario?.variant))?.[1];
  return level === undefined || level === null || level === "" ? null : text(level);
}

/**
 * One results.json (labkit.results/1, any of its versions) in the form the page shows.
 * Null when it is not a results document.
 */
export function readResults(doc) {
  if (!doc || typeof doc !== "object" || !Array.isArray(doc.checks)) return null;
  const checks = doc.checks.filter((c) => c && typeof c === "object").map(readCheck);
  const build = doc.build ?? {};
  const isVoid = doc.void === true || doc.verdict === "void";
  // `verdict` came later than `passed`; the oldest documents have neither for certain.
  const passed = doc.passed ?? !checks.some((c) => c.required && c.state !== "pass");
  const score = number(doc.score?.possible) ? { earned: doc.score.earned, possible: doc.score.possible } : null;
  const task = number(doc.task?.checks_total)
    ? { passed: doc.task.checks_passed, total: doc.task.checks_total, regressions: list(doc.task.regressions).map(text) }
    : null;
  return {
    end: isVoid ? "void" : build.ok === false ? "build" : passed ? "pass" : "fail",
    scenario: text(doc.scenario?.id),
    level: levelOf(doc),
    generatedAt: text(doc.generated_at),
    runId: text(doc.run_id ?? doc.run?.run_id),
    checks,
    score,
    task,
    buildErrors: list(build.errors).map(text),
    buildLog: list(build.log_tail).map(text),
    voidReason: text(doc.infrastructure_error?.text),
    notes: list(doc.findings).map((f) => text(f?.text)).filter(Boolean),
    cpu: number(doc.run?.renode_cpu_seconds) !== null && number(doc.run?.renode_cpu_budget) !== null
      ? { used: doc.run.renode_cpu_seconds, budget: doc.run.renode_cpu_budget } : null,
  };
}

/**
 * What a run says when its scenario writes no results.json: the [PASS] and [FAIL] lines and the exit
 * code (0 passed, 3 void, anything else failed). Null when even those are missing.
 */
export function readLog(lines, exitCode) {
  const seen = new Set();
  const checks = [];
  for (const line of lines) {
    const m = /^\[(PASS|FAIL|NOT JUDGED)\]\s+(.*)$/.exec(line);
    if (!m) continue;
    const cut = m[2].indexOf(": ");
    const title = cut < 0 ? m[2] : m[2].slice(0, cut);
    if (seen.has(title)) continue; // some harnesses print a summary with the same lines again
    seen.add(title);
    checks.push(readCheck({ id: title, title, detail: cut < 0 ? "" : m[2].slice(cut + 2),
      passed: { PASS: true, FAIL: false }[m[1]] ?? null }, checks.length));
  }
  const errors = compilerErrors(lines);
  if (!checks.length && !(errors.length && exitCode !== 0)) return null;
  const end = exitCode === 3 ? "void" : exitCode === 0 ? "pass" : checks.length ? "fail" : "build";
  return { end, scenario: "", level: null, generatedAt: "", runId: "", checks, score: null, task: null,
    buildErrors: end === "build" ? errors : [], buildLog: end === "build" ? lines.slice(-80) : [], voidReason: "",
    notes: [], cpu: null };
}

export const compilerErrors = (lines) =>
  lines.filter((l) => /:\d+(:\d+)?: (fatal )?error:|undefined reference to|multiple definition of/.test(l)).slice(0, 10);

/**
 * What to show when a run has ended. A result counts as this run's only if its file changed: a run
 * that died before it could write one leaves the earlier file in place.
 *
 * before, after: { results, report } with the text of results.json and a mark of report.html
 * (null: no such file).
 */
export function endOfRun({ before, after, lines, exitCode, stopped }) {
  if (after.results !== null && after.results !== before.results) {
    let doc = null;
    try { doc = readResults(JSON.parse(after.results)); } catch { /* cut short while it was written */ }
    if (doc) return doc;
  }
  if (stopped) return { end: "stopped", checks: [] };
  const fromLog = readLog(lines, exitCode);
  if (fromLog) return { ...fromLog, report: after.report !== null && after.report !== before.report };
  if (after.report !== null && after.report !== before.report && [0, 1, 3].includes(exitCode)) {
    return { end: { 0: "pass", 1: "fail", 3: "void" }[exitCode], checks: [], voidReason: "", buildErrors: [], buildLog: [],
      notes: [], report: true };
  }
  return { end: "none", checks: [], exitCode };
}

export function count(result, state) {
  return result.checks.filter((c) => c.state === state).length;
}

/** The one line that says how things stand. */
export function headline(result) {
  const total = result.checks.length;
  const failed = count(result, "fail");
  const noun = total === 1 ? "check" : "checks";
  switch (result.end) {
    case "pass": {
      if (!total) return "Passed";
      const passed = count(result, "pass");
      return passed === total ? (total === 1 ? "The check passed" : `All ${total} checks passed`)
        : `Passed, ${passed} of ${total} checks`;
    }
    case "fail": {
      const unseen = count(result, "not-run");
      return failed ? `${failed} of ${total} ${noun} failed${unseen ? `, ${unseen} not run` : ""}` : "Failed";
    }
    case "build": return "The build failed";
    case "void": return "This run does not count";
    case "stopped": return "Stopped, no result";
    default: return "This run left no result";
  }
}

/** Failed checks with the one to start with first: the first required one, in the grader's order. */
export function failures(result) {
  const failed = result.checks.filter((c) => c.state === "fail");
  const first = failed.find((c) => c.required) ?? failed[0];
  return first ? [first, ...failed.filter((c) => c !== first)] : [];
}

/** What changed between two judged runs, by check id. Null when there is nothing to compare. */
export function changes(before, result) {
  if (!before) return null;
  const now = (state) => (c) => c.state === state && c.id in before;
  const fixed = result.checks.filter((c) => now("pass")(c) && before[c.id] === "fail");
  const broken = result.checks.filter((c) => now("fail")(c) && before[c.id] === "pass");
  return { fixed, broken };
}

export const statesOf = (result) => Object.fromEntries(result.checks.map((c) => [c.id, c.state]));

/** What a participant sends to the instructor after a run that does not count. */
export function voidDetails(result) {
  return [`Scenario: ${result.scenario || "not recorded"}${result.level ? `, level ${result.level}` : ""}`,
    `Run id: ${result.runId || "not recorded"}`, `Time: ${result.generatedAt || "not recorded"}`,
    `Reason: ${result.voidReason || "not recorded"}`, ...result.notes.map((n) => `Note: ${n}`)].join("\n");
}

// ── Places in logs ────────────────────────────────────────────────

/** Files a reason points into: "bus.log 356281", "uart.log line 4", "motor.log". */
export function logPlaces(reason) {
  const places = new Map();
  for (const m of reason.matchAll(/(?<![\w./-])([\w-][\w.-]*\.(?:log|txt|csv))\b(?:\s+line\s+(\d+))?(?:\s+(?:at\s+)?(\d{3,})\b)?/g)) {
    const place = { file: m[1], line: m[2] ? Number(m[2]) : null, at: m[3] ?? null };
    const key = JSON.stringify(place);
    if (!places.has(key)) places.set(key, place);
  }
  const all = [...places.values()];
  // "bus.log" alone adds nothing beside "bus.log 356281"
  return all.filter((p) => p.line || p.at || !all.some((q) => q !== p && q.file === p.file && (q.line || q.at)));
}

export const placeName = (p) => (p.line ? `${p.file}, line ${p.line}` : p.at ? `${p.file} at ${p.at}` : p.file);

/** The lines of a log around a place, or its last lines when the place is not found. */
export function excerpt(content, place, around = 6) {
  const lines = content.replace(/\n$/, "").split("\n");
  let hit = -1;
  if (place.line) hit = place.line <= lines.length ? place.line - 1 : -1;
  else if (place.at) {
    const at = Number(place.at);
    const first = (l) => (/^\s*\d+(?=\s|$)/.test(l) ? parseInt(l, 10) : NaN);
    hit = lines.findIndex((l) => first(l) === at);
    if (hit < 0) hit = lines.findIndex((l) => new RegExp(`(?<!\\d)${place.at}(?!\\d)`).test(l));
    // Logs that begin each line with the time: the first line after the moment asked for.
    if (hit < 0) hit = lines.findIndex((l) => first(l) > at);
  }
  const found = hit >= 0;
  const from = found ? Math.max(0, hit - around) : Math.max(0, lines.length - 2 * around - 1);
  return { found, total: lines.length,
    lines: lines.slice(from, from + 2 * around + 1).map((l, i) => ({ number: from + i + 1, text: l, hit: from + i === hit })) };
}

/** File names in the listing nginx makes of /output/. */
export function listing(html) {
  return [...html.matchAll(/<a href="([^"?/][^"/]*)">/g)].map((m) => decodeURIComponent(m[1]))
    .filter((name) => name !== "report.html" && name !== "results.json" && !name.startsWith(".")).sort();
}

// ── Hints ─────────────────────────────────────────────────────────

/**
 * hints.md: a section for each hint ("## Hint 3"), its first line may name checks: "(`token`, `reply`)".
 * Text before the first hint is left out.
 */
export function readHints(markdown) {
  const parts = markdown.replace(/\r\n/g, "\n").split(/^##[ \t]+(.+)$/m);
  const hints = [];
  for (let i = 1; i < parts.length; i += 2) {
    const body = parts[i + 1].trim();
    if (!body) continue;
    const topic = /^\(([^)]*)\)/.exec(body);
    const checks = topic ? [...topic[1].matchAll(/`([^`]+)`/g)].map((m) => m[1]) : [];
    hints.push({ title: parts[i].trim(), checks, body });
  }
  return hints;
}

// ── Words ─────────────────────────────────────────────────────────

export function clock(seconds) {
  const s = Math.max(0, Math.round(seconds));
  const pad = (n) => String(n).padStart(2, "0");
  return s < 3600 ? `${Math.floor(s / 60)}:${pad(s % 60)}` : `${Math.floor(s / 3600)}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}`;
}

/** The time of a result as a person here reads it; the day only when it is not today. */
export function when(stamp, now = new Date()) {
  const date = new Date(/^\d{4}-\d\d-\d\d \d/.test(stamp) ? stamp.replace(" ", "T") : stamp);
  if (!stamp || Number.isNaN(date.getTime())) return "";
  const time = date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return date.toDateString() === now.toDateString() ? time
    : `${date.toLocaleDateString([], { day: "numeric", month: "short" })}, ${time}`;
}

export const slug = (heading) => heading.toLowerCase().trim().replace(/[^\p{L}\p{N}\s_-]/gu, "").replace(/\s/g, "-");
