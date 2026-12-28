// The panel beside the editor: Run and its state, Task, Results, Hints, Log.
// Decisions and their reasons: docs/ui/design.md. What the words mean is in core.js.
import * as core from "./core.js";
import { marked } from "./vendor/marked.esm.js";

const NARROW = 860; // below this the panel and the editor take turns
const MIN_WIDTH = 320;
const MIN_EDITOR = 480;
const RAIL = 48;
const KEEP_LINES = 5000;
const SAVE_DELAY_MS = 700; // the editor saves 500 ms after the last key (code-server/User/settings.json)
const MAX_LOG_BYTES = 20e6;

// ── Small helpers ─────────────────────────────────────────────────

function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "class") el.className = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false && c !== ""));
  return el;
}

const PATHS = {
  pass: "M3 8.5l3.2 3.2L13 4.8", fail: "M4 4l8 8M12 4l-8 8", build: "M4 4l8 8M12 4l-8 8", void: "M8 2l6 6-6 6-6-6z",
  none: "M8 3v6M8 12.6v.2", stopped: "M4 4h8v8H4z", running: "M8 2a6 6 0 1 1-6 6", idle: "M4 8h8",
  "not-run": "M4 8h8", "not-judged": "M4 8h8", play: "M5 3l8 5-8 5z", close: "M6 3l5 5-5 5M13 3v10", open: "M10 3L5 8l5 5M3 3v10",
};
function icon(name, extra = "") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  if (extra) svg.setAttribute("class", extra);
  const path = document.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", PATHS[name]);
  if (name === "play" || name === "stopped") path.setAttribute("fill", "currentColor");
  svg.append(path);
  return svg;
}

const memory = {
  get(key, otherwise) {
    try { return JSON.parse(localStorage.getItem(`lab.${key}`)) ?? otherwise; } catch { return otherwise; }
  },
  set(key, value) {
    try { localStorage.setItem(`lab.${key}`, JSON.stringify(value)); } catch { /* private window: forget */ }
  },
};

/** The text of a file, null if there is none. Throws when the server does not answer. */
async function fetchText(path) {
  const res = await fetch(path, { cache: "no-store" });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.text();
}

const wait = (ms) => new Promise((ok) => setTimeout(ok, ms));

// ── State ─────────────────────────────────────────────────────────

const state = {
  phase: "idle", // idle, starting, running, stopping
  result: null, // what the last run left (core.endOfRun), or the result found on loading
  delta: null, // changes since the run before
  lines: [],
  startedAt: 0, // ms, of the run in progress
  lastKeyAt: 0,
  tab: null,
  tabTouched: false, // the reader chose a tab during this run
  open: true,
  width: memory.get("width", null),
  statement: null,
  hints: [],
  hintFilter: null,
  files: [],
  hasReport: false,
};
const busy = () => state.phase !== "idle";

// ── Skeleton ──────────────────────────────────────────────────────

const TABS = [["task", "Task"], ["results", "Results"], ["hints", "Hints"], ["log", "Log"]];
const ui = {};

function build() {
  ui.run = h("button", { class: "lab-run", type: "button", id: "lab-run", onclick: runOrStop });
  ui.headline = h("strong");
  ui.detail = h("small");
  ui.announce = h("div", { class: "lab-hidden", role: "status" });
  ui.splitter = h("div", { id: "lab-splitter", role: "separator", tabindex: 0, "aria-orientation": "vertical",
    "aria-label": "Width of the lab panel", "aria-controls": "lab-panel", title: "Drag, or use the arrow keys" });
  ui.tabs = Object.fromEntries(TABS.map(([id, name]) => [id, h("button", { type: "button", role: "tab",
    id: `lab-tab-${id}`, "aria-controls": `lab-${id}`, onclick: () => { state.tabTouched = true; show(id); } }, name)]));
  ui.tablist = h("div", { class: "lab-tabs", role: "tablist", "aria-label": "Lab", onkeydown: onTabKey }, Object.values(ui.tabs));
  ui.panes = Object.fromEntries(TABS.map(([id]) => [id, h("div", { class: "lab-pane", role: "tabpanel", id: `lab-${id}`,
    tabindex: 0, "aria-labelledby": `lab-tab-${id}` })]));
  ui.logText = h("div", { id: "lab-log-text", tabindex: 0, role: "log", "aria-live": "off", "aria-label": "Output of the run" });
  ui.logBar = h("div", { class: "lab-bar" });
  ui.panes.log.removeAttribute("tabindex");
  ui.panes.log.append(ui.logBar, ui.logText);
  ui.panel = h("section", { id: "lab-panel", class: "lab", "aria-label": "Lab panel" },
    ui.splitter,
    h("div", { class: "lab-top" }, ui.run, h("div", { class: "lab-state" }, ui.headline, ui.detail),
      h("button", { class: "lab-icon", type: "button", id: "lab-close", title: "Fold the panel away",
        "aria-label": "Fold the panel away", onclick: () => setOpen(false, true) }, icon("close"))),
    ui.tablist,
    h("div", { style: "min-height:0" }, Object.values(ui.panes)));
  ui.railRun = h("button", { class: "lab-run", type: "button", onclick: runOrStop });
  ui.railState = h("button", { class: "lab-turned", type: "button", title: "Open the lab panel", onclick: () => setOpen(true, true) });
  ui.rail = h("section", { id: "lab-rail", class: "lab", "aria-label": "Lab panel, folded away" },
    h("button", { class: "lab-icon", type: "button", id: "lab-open", title: "Open the lab panel", "aria-label": "Open the lab panel",
      onclick: () => setOpen(true, true) }, icon("open")), ui.railRun, ui.railState);
  document.body.append(ui.panel, ui.rail, h("div", { class: "lab" }, ui.announce));

  // Keys typed in the panel are not for the editor, which listens on the window.
  for (const part of [ui.panel, ui.rail]) part.addEventListener("keydown", (e) => { if (!shortcut(e)) e.stopPropagation(); });
  window.addEventListener("keydown", (e) => {
    const does = shortcut(e);
    if (!does) {
      if (!ui.panel.contains(e.target)) state.lastKeyAt = Date.now();
      return;
    }
    e.preventDefault();
    e.stopImmediatePropagation();
    if (!e.repeat) does();
  }, true);
  splitter();
  followTheme();
}

/** Ctrl+Alt+R and Ctrl+Alt+J. AltGr sends Ctrl+Alt on some systems and types characters: not ours. */
function shortcut(e) {
  if (!e.ctrlKey || !e.altKey || e.shiftKey || e.metaKey || e.getModifierState("AltGraph")) return null;
  return { KeyR: runOrStop, KeyJ: jump }[e.code] ?? null;
}

let cameFrom = null;
function jump() {
  if (ui.panel.contains(document.activeElement) || ui.rail.contains(document.activeElement)) {
    if (isNarrow()) setOpen(false);
    const editor = cameFrom?.isConnected ? cameFrom : document.querySelector(".monaco-editor textarea, .monaco-workbench textarea");
    (editor ?? document.body).focus();
    return;
  }
  cameFrom = document.activeElement;
  setOpen(true);
  ui.tabs[state.tab].focus();
}

function onTabKey(e) {
  const ids = TABS.map(([id]) => id).filter((id) => !ui.tabs[id].hidden);
  const now = ids.indexOf(state.tab);
  const next = { ArrowRight: (now + 1) % ids.length, ArrowLeft: (now + ids.length - 1) % ids.length, Home: 0, End: ids.length - 1 }[e.key];
  if (next === undefined) return;
  e.preventDefault();
  state.tabTouched = true;
  show(ids[next]);
  ui.tabs[ids[next]].focus();
}

const places = {}; // where each tab was scrolled to
function show(id) {
  if (state.tab) places[state.tab] = ui.panes[state.tab].scrollTop;
  state.tab = id;
  for (const [name] of TABS) {
    const on = name === id;
    ui.tabs[name].setAttribute("aria-selected", String(on));
    ui.tabs[name].tabIndex = on ? 0 : -1;
    ui.panes[name].hidden = !on;
  }
  ui.panes[id].scrollTop = places[id] ?? 0;
  ui.tabs[id].querySelector(".lab-new")?.remove();
  if (id === "log") ui.logText.scrollTop = ui.logText.scrollHeight;
  memory.set("tab", id);
}

// ── Width, folding, theme ─────────────────────────────────────────

const whole = () => window.labReserve.wholeWidth();
const isNarrow = () => whole() < NARROW;
const maxWidth = () => Math.max(MIN_WIDTH, whole() - MIN_EDITOR);
const clamp = (px) => Math.round(Math.min(maxWidth(), Math.max(MIN_WIDTH, px)));

function layout() {
  const narrow = isNarrow();
  const width = clamp(state.width ?? Math.min(560, Math.max(380, whole() * 0.36)));
  document.documentElement.style.setProperty("--lab-width", `${width}px`);
  ui.panel.classList.toggle("whole", narrow);
  ui.panel.hidden = !state.open;
  ui.rail.hidden = state.open;
  ui.splitter.setAttribute("aria-valuemin", MIN_WIDTH);
  ui.splitter.setAttribute("aria-valuemax", maxWidth());
  ui.splitter.setAttribute("aria-valuenow", width);
  ui.splitter.setAttribute("aria-valuetext", `${width} pixels`);
  window.labReserve.set(!state.open ? RAIL : narrow ? 0 : width);
}

function setOpen(open, moveFocus = false) {
  state.open = open;
  if (!isNarrow()) memory.set("open", open);
  layout();
  if (moveFocus) document.getElementById(open ? "lab-close" : "lab-open").focus();
}

function splitter() {
  const set = (px) => { state.width = clamp(px); memory.set("width", state.width); layout(); };
  const now = () => Number(ui.splitter.getAttribute("aria-valuenow"));
  ui.splitter.addEventListener("keydown", (e) => {
    const step = e.shiftKey ? 80 : 20;
    const does = { ArrowLeft: () => set(now() + step), ArrowRight: () => set(now() - step), Home: () => set(MIN_WIDTH),
      End: () => set(maxWidth()), Enter: () => setOpen(false, true) }[e.key];
    if (!does) return;
    e.preventDefault();
    does();
  });
  let frame = 0;
  ui.splitter.addEventListener("pointerdown", (e) => {
    ui.splitter.setPointerCapture(e.pointerId);
    ui.splitter.classList.add("moving");
    e.preventDefault();
  });
  ui.splitter.addEventListener("pointermove", (e) => {
    if (!ui.splitter.hasPointerCapture(e.pointerId)) return;
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => set(whole() - e.clientX));
  });
  ui.splitter.addEventListener("lostpointercapture", () => ui.splitter.classList.remove("moving"));
  ui.splitter.addEventListener("dblclick", () => { state.width = null; memory.set("width", null); layout(); });
  let wasNarrow = isNarrow();
  window.addEventListener("resize", () => {
    if (isNarrow() !== wasNarrow) {
      wasNarrow = !wasNarrow;
      state.open = wasNarrow ? false : memory.get("open", true);
    }
    layout();
  });
}

function followTheme() {
  const apply = () => {
    const bench = document.querySelector(".monaco-workbench");
    const light = bench && (bench.classList.contains("vs") || bench.classList.contains("hc-light"));
    for (const el of document.querySelectorAll(".lab")) el.dataset.theme = light ? "light" : "dark";
  };
  apply();
  const watch = new MutationObserver(() => {
    const bench = document.querySelector(".monaco-workbench");
    if (!bench) return;
    apply();
    watch.disconnect();
    new MutationObserver(apply).observe(bench, { attributes: true, attributeFilter: ["class"] });
  });
  watch.observe(document.body, { childList: true, subtree: true });
}

// ── The line beside Run ───────────────────────────────────────────

function drawState() {
  const { phase, result } = state;
  const running = busy();
  for (const [button, short] of [[ui.run, false], [ui.railRun, true]]) {
    button.dataset.does = running ? "stop" : "run";
    const label = phase === "stopping" ? "Stopping" : running ? "Stop" : "Run";
    button.replaceChildren(short ? icon(running ? "stopped" : "play") : label);
    button.title = `${label} (Ctrl+Alt+R)`;
    button.setAttribute("aria-label", label);
    button.setAttribute("aria-disabled", String(phase === "stopping"));
  }
  const kind = running ? "running" : result ? result.end : "idle";
  const words = phase === "stopping" ? "Stopping" : running ? "Running" : result ? core.headline(result) : "Not run yet";
  ui.headline.className = `is-${kind}`;
  ui.headline.replaceChildren(icon(kind, running ? "lab-turning" : ""), h("span", {}, words));
  ui.railState.className = `lab-turned is-${kind}`;
  ui.railState.replaceChildren(icon(kind, running ? "lab-turning" : ""), words);
  drawDetail();
}

function drawDetail() {
  if (!busy()) {
    const time = state.result && core.when(state.result.generatedAt);
    ui.detail.textContent = !state.result ? "Run builds your firmware and runs it in the simulator"
      : [state.result.level && `Level ${state.result.level}`, time && `run at ${time}`].filter(Boolean).join(", ");
    return;
  }
  const last = memory.get("seconds", null);
  const passed = core.clock((Date.now() - state.startedAt) / 1000);
  ui.detail.textContent = last ? `${passed}, the last run took ${core.clock(last)}` : passed;
  const live = document.getElementById("lab-latest");
  if (live) live.textContent = state.lines.findLast((l) => l.trim()) ?? "Waiting for the first line of output";
}

const announce = (words) => { ui.announce.textContent = words; };

// ── Runs ──────────────────────────────────────────────────────────

async function snapshot() {
  const [results, report] = await Promise.all([
    fetchText("/output/results.json").catch(() => null),
    fetch("/output/report.html", { cache: "no-store" }).then(async (r) => (r.ok ? r.text() : null)).catch(() => null),
  ]);
  return { results, report };
}

/** A short mark of a snapshot, to recognise it after a reload. */
async function markOf({ results, report }) {
  const mark = (s) => (s === null ? null : `${s.length}:${[...s].reduce((n, c) => (n * 31 + c.charCodeAt(0)) | 0, 7)}`);
  return { results: mark(results), report: mark(report) };
}

async function runOrStop() {
  if (state.phase === "stopping" || state.phase === "starting") return;
  if (state.phase === "running") {
    if (Date.now() - state.startedAt < 600) return; // the second half of a double click
    state.phase = "stopping";
    drawState();
    announce("Stopping");
    fetch("/api/stop", { method: "POST" }).catch(() => {});
    return;
  }
  state.phase = "starting";
  const status = await serverStatus();
  if (status?.running) return follow("/api/events", status); // another page started one
  begin(Date.now());
  const before = await markOf(await snapshot());
  memory.set("before", { ...before, startedAt: state.startedAt });
  await wait(Math.max(0, state.lastKeyAt + SAVE_DELAY_MS - Date.now()));
  if (state.phase === "stopping") return finish(before, null, true); // stopped before it was sent
  await stream("/api/run", { method: "POST" }, before);
}

function begin(startedAt) {
  Object.assign(state, { phase: "running", startedAt, lines: [], tabTouched: false });
  ui.logText.replaceChildren();
  if (ui.back) ui.back.hidden = true; // the check it leads to is about to go
  drawState();
  drawResults();
  drawLogBar();
  announce("Running");
  clearInterval(state.ticker);
  state.ticker = setInterval(drawDetail, 1000);
}

const serverStatus = () => fetch("/api/status", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);

/** Join a run that this page did not start. */
async function follow(path, status) {
  begin(Date.now() - (status.elapsed ?? 0) * 1000);
  // The files as they were before the run; if another browser started it, as they are now:
  // a harness writes its result at the very end.
  const kept = memory.get("before", null);
  const before = kept && Math.abs(kept.startedAt - state.startedAt) < 10000 ? kept : await markOf(await snapshot());
  await stream(path, {}, before);
}

async function stream(path, options, before) {
  let exitCode = null;
  try {
    const res = await fetch(path, options);
    if (!res.ok || !res.body) throw new Error(`the runner answered ${res.status}`);
    const events = new core.EventStream();
    const decoder = new TextDecoder();
    const reader = res.body.getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      for (const { event, data } of events.push(decoder.decode(value, { stream: true }))) {
        if (event === "done") exitCode = Number.parseInt(data, 10);
        else addLine(data);
      }
    }
  } catch (error) {
    addLine(`[ERROR] ${error.message}`);
  }
  let status = await serverStatus();
  // The stream broke off, or the run belongs to another page: wait for its end.
  while (status?.running) {
    await wait(1000);
    if (status.elapsed !== undefined) { // a runner that keeps the output: read it again from the start
      state.lines = [];
      ui.logText.replaceChildren();
      return stream("/api/events", {}, before);
    }
    status = await serverStatus();
  }
  if (exitCode === null || Number.isNaN(exitCode)) exitCode = status?.exit_code ?? 1;
  await finish(before, exitCode, status?.stopped ?? state.phase === "stopping");
}

async function finish(before, exitCode, stopped) {
  clearInterval(state.ticker);
  const files = await snapshot();
  const mark = await markOf(files);
  // Compare marks, hand over texts: core.endOfRun needs the text of the new result only.
  const result = core.endOfRun({
    before: { results: mark.results === before.results ? files.results : null, report: mark.report === before.report ? files.report : null },
    after: files, lines: state.lines, exitCode, stopped,
  });
  if (!["stopped", "none"].includes(result.end)) memory.set("seconds", (Date.now() - state.startedAt) / 1000);
  if (!result.generatedAt) result.generatedAt = new Date().toISOString();
  state.phase = "idle";
  state.result = result;
  remember(result);
  state.hasReport = result.report ?? (files.report !== null && mark.report !== before.report);
  await loadFiles();
  drawState();
  drawResults();
  drawLogBar();
  const next = core.failures(result)[0];
  announce(core.headline(result) + (next ? `. Start with: ${next.title}` : ""));
  if (!state.tabTouched) show("results");
  else if (state.tab !== "results" && !ui.tabs.results.querySelector(".lab-new")) {
    ui.tabs.results.append(h("span", { class: "lab-new", title: "New result" }));
  }
}

/** Keep the outcome of each check, to say after the next run what changed. A failed build judges nothing: skip it. */
function remember(result) {
  state.delta = null;
  if (!["pass", "fail"].includes(result.end) || !result.checks.length) return;
  const key = `${result.scenario}/${result.level ?? ""}`;
  const kept = memory.get("runs", null);
  const same = kept?.key === key ? kept : null;
  if (same?.time === result.generatedAt) {
    state.delta = core.changes(same.before, result);
    return;
  }
  state.delta = core.changes(same?.states ?? null, result);
  memory.set("runs", { key, time: result.generatedAt, states: core.statesOf(result), before: same?.states ?? null });
}

async function loadFiles() {
  const html = await fetchText("/output/").catch(() => null);
  state.files = html ? core.listing(html) : [];
}

// ── Log ───────────────────────────────────────────────────────────

function addLine(line) {
  state.lines.push(line);
  const el = ui.logText;
  const following = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
  el.append(h("div", { class: core.lineKind(line) }, line));
  if (state.lines.length > KEEP_LINES) {
    state.lines.shift();
    el.firstChild.remove();
  }
  if (following) el.scrollTop = el.scrollHeight;
}

function drawLogBar() {
  ui.logBar.replaceChildren(
    h("span", { class: "lab-quiet", style: "flex:1" }, state.lines.length || busy() ? "Everything the run printed"
      : "The output of a run appears here"),
    state.lines.length > 0 && copyButton("Copy all", () => state.lines.join("\n")));
}

function copyButton(label, content) {
  const button = h("button", { class: "lab-act", type: "button", onclick: async () => {
    let done = true;
    try { await navigator.clipboard.writeText(content()); } catch { done = legacyCopy(content()); }
    button.textContent = done ? "Copied" : "Could not copy";
    announce(button.textContent);
    setTimeout(() => { button.textContent = label; }, 2000);
  } }, label);
  return button;
}

/** The clipboard needs https or localhost; a lab is often plain http on another machine. */
function legacyCopy(content) {
  const box = h("textarea", { class: "lab-hidden" });
  box.value = content;
  const focus = document.activeElement;
  ui.panel.append(box);
  box.select();
  let done = false;
  try { done = document.execCommand("copy"); } catch { /* reported by the caller */ }
  box.remove();
  focus?.focus();
  return done;
}

// ── Results ───────────────────────────────────────────────────────

function drawResults() {
  const pane = ui.panes.results;
  pane.scrollTop = 0;
  places.results = 0;
  if (busy()) {
    pane.replaceChildren(
      h("div", { class: "lab-verdict" }, h("h2", {}, "Running"),
        h("p", {}, "You can go on reading or editing. What you change after the build counts for the next run.")),
      h("div", { class: "lab-section" }, h("h3", {}, "Latest output"),
        h("div", { class: "lab-lines wraps" }, h("span", { id: "lab-latest" }))));
    return drawDetail();
  }
  const { result } = state;
  if (!result) {
    pane.replaceChildren(h("div", { class: "lab-verdict" }, h("h2", {}, "No result yet"),
      h("p", {}, "Press Run to build your firmware, run it in the simulator and see which checks it passes. " +
        "The starter code may be run as it is.")));
    // An older scenario leaves only a report: say that there is one, not what it says.
    if (state.hasReport) {
      pane.append(h("div", { class: "lab-section" }, h("p", {}, "An earlier run left a report."),
        h("a", { class: "lab-act", href: "/output/report.html", target: "_blank", rel: "noopener" }, "Open the earlier report")));
    }
    return undefined;
  }
  pane.replaceChildren(...[verdict(result), notice(result), changed(result), ...checks(result), further(result)].filter(Boolean));
}

function verdict(result) {
  const facts = [];
  if (result.level) facts.push(`Level ${result.level}`);
  const time = core.when(result.generatedAt);
  if (time) facts.push(`run at ${time}`);
  if (result.score && result.end !== "void") facts.push(`${result.score.earned} of ${result.score.possible} points`);
  if (result.cpu) facts.push(`simulator used ${Math.round(result.cpu.used)} of ${Math.round(result.cpu.budget)} s of processor time`);
  const task = result.task && result.end !== "void" && result.end !== "pass"
    && `${result.task.passed} of the ${result.task.total} checks that the starter does not pass`;
  return h("div", { class: "lab-verdict" },
    h("h2", { class: `is-${result.end}` }, core.headline(result)),
    facts.length > 0 && h("p", {}, facts.join(", ")),
    task && h("p", {}, `Your progress: ${task}`),
    result.checks.length > 1 && h("div", { class: "lab-strip", "aria-hidden": "true" },
      result.checks.map((c) => h("i", { class: c.state, title: `${c.title}: ${STATE_WORDS[c.state]}` },
        ["pass", "fail"].includes(c.state) && icon(c.state)))));
}

const STATE_WORDS = { pass: "passed", fail: "failed", "not-run": "not run", "not-judged": "not judged" };

function lines(content, extra = {}) {
  return h("div", { class: "lab-lines", tabindex: 0, ...extra }, content.map((l) => h("span", {}, l || " ")));
}

function notice(result) {
  const tail = state.lines.filter((l) => l.trim()).slice(-12);
  if (result.end === "void") {
    return h("div", { class: "lab-notice" },
      h("p", {}, "The platform could not judge this run. It is neither passed nor failed, and nothing is held against your code."),
      result.voidReason && h("p", { class: "lab-reason" }, result.voidReason),
      result.notes.map((n) => h("p", {}, n)),
      h("p", {}, "Run again. If it happens a second time, send the details to your instructor."),
      h("div", { class: "lab-acts" }, copyButton("Copy details for the instructor", () => core.voidDetails(result))));
  }
  if (result.end === "stopped") {
    return h("p", {}, "You stopped this run before it was judged. It says nothing about your code.");
  }
  if (result.end === "none") {
    return h("div", { class: "lab-notice" },
      h("p", {}, `The run ended (exit code ${result.exitCode}) before a result was written, so there is nothing to judge your code by. ` +
        "An earlier result is not shown in its place."),
      tail.length > 0 && h("p", {}, "The last lines it printed:"),
      tail.length > 0 && lines(tail, { "aria-label": "Last lines of the output" }),
      h("p", {}, "If these lines name your files, start there. If not, run again, and then tell your instructor."));
  }
  if (result.end === "build") {
    return h("div", { class: "lab-section" }, h("h3", {}, "Start here: the first error"),
      h("div", { class: "lab-check" },
        result.buildErrors.length ? lines(result.buildErrors.slice(0, 1), { class: "lab-lines wraps", "aria-label": "First error" })
          : h("p", {}, "The compiler named no line. Read the end of its output."),
        h("p", { class: "lab-quiet" }, "Later errors are often caused by the first. Nothing was simulated."),
        result.buildErrors.length > 1 && h("details", {}, h("summary", {}, `${result.buildErrors.length - 1} more`),
          lines(result.buildErrors.slice(1), { "aria-label": "Further errors" })),
        result.buildLog.length > 0 && h("details", {}, h("summary", {}, "Compiler output"),
          lines(result.buildLog, { "aria-label": "Compiler output" }))));
  }
  return null;
}

function changed(result) {
  if (!state.delta) return null;
  const { fixed, broken } = state.delta;
  const names = (cs) => cs.map((c) => c.title).join("; ");
  return h("div", { class: "lab-section" }, h("h3", {}, "Since the last judged run"),
    fixed.length > 0 && h("p", {}, h("span", { class: "is-pass" }, "Now passes: "), names(fixed)),
    broken.length > 0 && h("p", {}, h("span", { class: "is-fail" }, "Passed before, fails now: "), names(broken)),
    !fixed.length && !broken.length && h("p", { class: "lab-quiet" }, "The same checks pass and fail."));
}

function checks(result) {
  // A failed build is told by the compiler's words, above; its check would only repeat them.
  const failed = core.failures(result).filter((c) => result.end !== "build" || c.id !== "build");
  const rest = failed.slice(1);
  const group = (which, title) => {
    const members = result.checks.filter((c) => c.state === which);
    if (!members.length) return null;
    const why = new Set(members.map((c) => c.reason));
    return h("details", { class: "lab-section" }, h("summary", {}, h("strong", {}, `${title} (${members.length})`)),
      why.size === 1 && which !== "pass" && [...why][0] && h("p", { class: "lab-quiet" }, [...why][0]),
      h("div", {}, members.map((c) => h("div", { class: "lab-row" }, h("span", { class: `is-${which === "pass" ? "pass" : "idle"}` }, icon(which)),
        h("div", {}, h("div", {}, c.title), c.reason && (why.size > 1 || which === "pass") && h("small", {}, c.reason))))));
  };
  return [
    failed.length > 0 && h("div", { class: "lab-section" }, h("h3", {}, result.end === "build" ? "Also failed" : "Start here"), openCheck(failed[0])),
    rest.length > 0 && h("div", { class: "lab-section" }, h("h3", {}, `${rest.length} more failed`),
      h("p", { class: "lab-quiet" }, "One mistake often fails several checks. Fix the first, then run again."),
      rest.map(foldedCheck)),
    group("not-run", "Not run"), group("not-judged", "Not judged"), group("pass", "Passed"),
  ];
}

const checkName = (c) => [c.title, !c.required && " (optional)", c.id !== c.title && [" ", h("code", {}, c.id)]].flat();
const openCheck = (c) => h("div", { class: "lab-check" }, h("h4", {}, checkName(c)), checkBody(c));

function foldedCheck(c) {
  const box = h("details", { class: "lab-check", ontoggle: () => { if (box.open && box.childElementCount === 1) box.append(checkBody(c)); } },
    h("summary", {}, checkName(c)));
  return box;
}

function checkBody(c) {
  const parts = core.reasonParts(c.reason);
  const more = h("div", {});
  const hints = state.hints.filter((hint) => hint.checks.includes(c.id));
  const facts = [["Expected", c.expected], ["Got", c.actual], ["In the task", c.see]].filter(([, v]) => v);
  const target = findInTask(c);
  return h("div", {},
    c.reason && (parts.length > 1 ? h("ul", { class: "lab-reason" }, parts.map((p) => h("li", {}, p))) : h("p", { class: "lab-reason" }, c.reason)),
    facts.length > 0 && h("dl", {}, facts.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)])),
    c.evidence.length > 0 && h("details", {}, h("summary", {}, `Evidence (${c.evidence.length})`), lines(c.evidence, { "aria-label": "Evidence" })),
    h("div", { class: "lab-acts" },
      core.logPlaces([c.reason, ...c.evidence].join("\n")).filter((p) => state.files.includes(p.file)).slice(0, 3).map((p) => placeButton(p, more)),
      target && h("button", { class: "lab-act", type: "button", onclick: () => goToTask(target) }, "See it in the task"),
      c.hint && toggleButton("Hint", more, () => h("p", {}, c.hint)),
      hints.length > 0 && h("button", { class: "lab-act", type: "button", onclick: () => goToHints(c) },
        hints.length === 1 ? "1 hint" : `${hints.length} hints`)),
    more);
}

function toggleButton(label, holder, make) {
  let shown = null;
  const button = h("button", { class: "lab-act", type: "button", "aria-expanded": "false", onclick: async () => {
    if (shown) { shown.remove(); shown = null; }
    else { shown = h("div", {}); holder.append(shown); shown.append(await make()); }
    button.setAttribute("aria-expanded", String(shown !== null));
  } }, label);
  return button;
}

function placeButton(place, holder) {
  const url = `/output/${encodeURIComponent(place.file)}`;
  return toggleButton(core.placeName(place), holder, async () => {
    const link = h("a", { href: url, target: "_blank", rel: "noopener" }, `Open all of ${place.file}`);
    let content = null;
    try {
      const head = await fetch(url, { method: "HEAD", cache: "no-store" });
      if (Number(head.headers.get("content-length")) > MAX_LOG_BYTES) return h("p", {}, "This log is too long to show here. ", link);
      content = await fetchText(url);
    } catch { /* told below */ }
    if (content === null) return h("p", {}, `${place.file} could not be read.`);
    const part = core.excerpt(content, place);
    const box = h("div", { class: `lab-lines${part.found ? " has-hit" : ""}`, tabindex: 0, "aria-label": `Lines of ${place.file}` },
      part.lines.map((l) => h("span", { class: l.hit ? "hit" : null }, l.text || " ")));
    return h("div", { class: "lab-section" },
      !part.found && (place.line || place.at) && h("p", { class: "lab-quiet" }, "This place is not in the log; these are its last lines."),
      box, h("p", { class: "lab-quiet" }, `Lines ${part.lines[0].number} to ${part.lines.at(-1).number} of ${part.total}. `, link));
  });
}

function further(result) {
  if (["stopped", "none"].includes(result.end) || (!state.hasReport && !state.files.length)) return null;
  const file = (name, label) => h("a", { class: "lab-act", href: `/output/${encodeURIComponent(name)}`, target: "_blank", rel: "noopener" }, label);
  return h("div", { class: "lab-section" }, h("h3", {}, "Files of this run"),
    h("div", { class: "lab-files" }, state.hasReport && file("report.html", "Full report"), state.files.map((name) => file(name, name))));
}

// ── Markdown ──────────────────────────────────────────────────────

/** Rendered Markdown without anything that runs: statements are text, wherever they come from. */
function markdown(source, prefix) {
  const doc = new DOMParser().parseFromString(marked.parse(source, { gfm: true, mangle: false, headerIds: false }), "text/html");
  for (const el of doc.querySelectorAll("script, style, link, meta, base, iframe, object, embed, form, template")) el.remove();
  for (const el of doc.body.querySelectorAll("*")) {
    for (const { name, value } of [...el.attributes]) {
      if (/^on|^style$|^srcdoc$|^id$|^name$/i.test(name)) el.removeAttribute(name);
      else if (/^(href|src|xlink:href|action|formaction)$/i.test(name)) {
        const url = value.trim();
        if (/^#/.test(url)) continue;
        try {
          const absolute = new URL(url, new URL("/spec/", location.href));
          if (!["http:", "https:", "mailto:"].includes(absolute.protocol) && !/^data:image\/(png|jpeg|gif|webp);/i.test(url)) throw new Error();
          el.setAttribute(name, absolute.href);
        } catch { el.removeAttribute(name); }
      }
    }
  }
  const body = h("div", { class: "lab-doc" });
  body.append(...document.adoptNode(doc.body).childNodes);
  for (const table of body.querySelectorAll("table")) {
    const wide = h("div", { class: "lab-wide", tabindex: 0, role: "region", "aria-label": "Table" });
    table.replaceWith(wide);
    wide.append(table);
  }
  for (const pre of body.querySelectorAll("pre")) pre.tabIndex = 0;
  const used = new Map();
  for (const heading of body.querySelectorAll("h1, h2, h3, h4")) {
    const name = core.slug(heading.textContent);
    const n = used.get(name) ?? 0;
    used.set(name, n + 1);
    heading.id = `${prefix}-${name}${n ? `-${n}` : ""}`;
  }
  for (const a of body.querySelectorAll("a[href]")) {
    const inside = a.getAttribute("href");
    if (!inside.startsWith("#")) { a.target = "_blank"; a.rel = "noopener"; continue; }
    a.addEventListener("click", (e) => {
      e.preventDefault();
      const target = document.getElementById(`${prefix}-${decodeURIComponent(inside.slice(1)).toLowerCase()}`);
      if (target) aim(target);
    });
  }
  return body;
}

// ── Task ──────────────────────────────────────────────────────────

async function loadTask() {
  const pane = ui.panes.task;
  let source = null;
  let pdf = false;
  try {
    source = await fetchText("/spec/problem.md");
    pdf = await fetch("/spec/problem.pdf", { method: "HEAD", cache: "no-store" }).then((r) => r.ok);
  } catch {
    return pane.replaceChildren(h("div", { class: "lab-pad" }, h("p", {}, "The task could not be loaded."),
      h("button", { class: "lab-act", type: "button", onclick: loadTask }, "Try again")));
  }
  const pdfLink = pdf && h("a", { class: "lab-act", href: "/spec/problem.pdf", target: "_blank", rel: "noopener" }, "Open the PDF");
  if (source === null) {
    return pane.replaceChildren(h("div", { class: "lab-pad" },
      h("p", {}, pdf ? "The task is a PDF." : "This lab has no task statement. Ask your instructor."), pdfLink));
  }
  const body = markdown(source, "task");
  state.statement = body;
  const sections = [...body.querySelectorAll("h1, h2, h3")];
  const choose = h("select", { "aria-label": "Go to a section of the task", onchange: () => {
    const target = document.getElementById(choose.value);
    if (target) aim(target, false);
  } }, sections.map((s) => h("option", { value: s.id }, `${s.tagName === "H3" ? "\u2003" : ""}${s.textContent}`)));
  ui.back = h("button", { class: "lab-act", type: "button", hidden: true, onclick: () => { ui.back.hidden = true; show("results"); ui.returnTo?.focus(); } },
    "Back to the check");
  pane.replaceChildren(h("div", { class: "lab-bar" }, choose, pdfLink, ui.back), body);
  // Show where the reader is, and find the place again after a reload.
  const place = `place.${core.slug(sections[0]?.textContent ?? "task")}`;
  let timer = 0;
  pane.addEventListener("scroll", () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (pane.hidden) return;
      const top = pane.getBoundingClientRect().top + 60;
      const here = sections.findLast((s) => s.getBoundingClientRect().top <= top) ?? sections[0];
      if (here) choose.value = here.id;
      memory.set(place, pane.scrollTop);
    }, 120);
  });
  places.task = memory.get(place, 0);
}

/** Where the statement speaks of a check: the section the grader names, else a table row or a line with its id. */
function findInTask(check) {
  if (!state.statement) return null;
  if (check.see) {
    const wanted = core.slug(check.see);
    const heading = [...state.statement.querySelectorAll("h1, h2, h3, h4")].find((el) => {
      const name = core.slug(el.textContent);
      return name && (wanted.includes(name) || name.includes(wanted));
    });
    if (heading) return heading;
  }
  const codes = [...state.statement.querySelectorAll("code")].filter((el) => el.textContent === check.id);
  const row = codes.map((el) => el.closest("tr")).find(Boolean);
  return row ?? codes[0]?.closest("li, p") ?? null;
}

function aim(target, mark = true) {
  for (const el of document.querySelectorAll(".lab-aim")) el.classList.remove("lab-aim");
  if (mark) target.classList.add("lab-aim");
  target.dataset.aim = "";
  target.tabIndex = -1;
  target.scrollIntoView({ block: /^H\d$/.test(target.tagName) ? "start" : "center", inline: "nearest" });
  if (mark) target.focus({ preventScroll: true });
}

function goToTask(target) {
  ui.returnTo = document.activeElement;
  state.tabTouched = true;
  show("task");
  ui.back.hidden = false;
  aim(target);
}

// ── Hints ─────────────────────────────────────────────────────────

async function loadHints() {
  const source = await fetchText("/spec/hints.md").catch(() => null);
  state.hints = source ? core.readHints(source) : [];
  ui.tabs.hints.hidden = state.hints.length === 0;
  drawHints();
}

function drawHints() {
  const { hints, hintFilter } = state;
  const chosen = hintFilter ? hints.filter((hint) => hint.checks.includes(hintFilter.id)) : hints;
  ui.panes.hints.replaceChildren(
    h("div", { class: "lab-pad" },
      hintFilter ? h("p", {}, "Hints for: ", h("strong", {}, hintFilter.title)) : h("p", {}, "From gentle to specific. Open one, try it, and come back only if you need the next."),
      hintFilter && h("div", { class: "lab-acts" }, h("button", { class: "lab-act", type: "button", onclick: () => { state.hintFilter = null; drawHints(); } }, "Show all hints"))),
    ...chosen.map((hint) => {
      const box = h("details", { class: "lab-hint", ontoggle: () => {
        if (box.open && box.childElementCount === 1) box.append(markdown(hint.body, `hint-${hints.indexOf(hint)}`));
      } }, h("summary", {}, hint.title));
      return box;
    }));
}

function goToHints(check) {
  state.hintFilter = check;
  state.tabTouched = true;
  drawHints();
  places.hints = 0;
  show("hints");
  ui.panes.hints.querySelector("summary")?.focus();
}

// ── Start ─────────────────────────────────────────────────────────

async function start() {
  build();
  ui.tabs.hints.hidden = true;
  state.open = isNarrow() ? false : memory.get("open", true);
  show("task");
  layout();
  drawState();
  drawResults();
  drawLogBar();

  const [status, files] = await Promise.all([serverStatus(), snapshot(), loadTask(), loadHints(), loadFiles()]);
  if (status?.running) {
    show("results");
    return follow("/api/events", status);
  }
  if (files.results) {
    try { state.result = core.readResults(JSON.parse(files.results)); } catch { /* shown as no result */ }
    if (state.result) remember(state.result);
  }
  state.hasReport = files.report !== null;
  const wanted = memory.get("tab", "task");
  show(!state.result || ui.tabs[wanted]?.hidden || !ui.tabs[wanted] ? "task" : wanted);
  drawState();
  drawResults();
}

start();
