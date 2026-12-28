// A small WebDriver BiDi client: drives the installed Firefox with no package to install.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export async function startFirefox({ binary = process.env.FIREFOX ?? "firefox", scratch = os.tmpdir() } = {}) {
  const profile = fs.mkdtempSync(path.join(scratch, "ff-profile-"));
  const child = spawn(binary, ["--headless", "--no-remote", "--profile", profile, "--remote-debugging-port", "0"],
    { stdio: ["ignore", "ignore", "pipe"] });
  const endpoint = await new Promise((ok, no) => {
    let text = "";
    const timer = setTimeout(() => no(new Error(`Firefox did not start: ${text}`)), 60000);
    child.on("error", no);
    child.stderr.on("data", (d) => {
      text += d;
      const m = /WebDriver BiDi listening on (ws:\S+)/.exec(text);
      if (m) { clearTimeout(timer); ok(m[1]); }
    });
  });
  const ws = new WebSocket(`${endpoint}/session`);
  await new Promise((ok, no) => { ws.onopen = ok; ws.onerror = no; });
  let id = 0;
  const waiting = new Map();
  const errors = [];
  ws.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id && waiting.has(m.id)) {
      const { ok, no } = waiting.get(m.id);
      waiting.delete(m.id);
      if (m.type === "error") no(new Error(`${m.error}: ${m.message}`)); else ok(m.result);
    } else if (m.method === "log.entryAdded" && m.params.level === "error") errors.push(m.params.text);
  };
  const call = (method, params = {}) => new Promise((ok, no) => {
    waiting.set(++id, { ok, no: (e) => no(new Error(`${method}: ${e.message}`)) });
    ws.send(JSON.stringify({ id, method, params }));
  });
  await call("session.new", { capabilities: {} });
  await call("session.subscribe", { events: ["log.entryAdded"] });
  const { context } = await call("browsingContext.create", { type: "tab" }); // the first tab may be a privileged page

  const KEYS = { Tab: "\uE004", Enter: "\uE007", Escape: "\uE00C", ArrowLeft: "\uE012", ArrowUp: "\uE013",
    ArrowRight: "\uE014", ArrowDown: "\uE015", Home: "\uE011", End: "\uE010", Control: "\uE009", Alt: "\uE00A",
    Shift: "\uE008", " ": " " };
  const page = {
    errors,
    size: (width, height) => call("browsingContext.setViewport", { context, viewport: { width, height } }),
    goto: (url) => call("browsingContext.navigate", { context, url, wait: "complete" }),
    async eval(expression) {
      const r = await call("script.evaluate", { expression: `(async () => JSON.stringify(await (${expression})))()`,
        target: { context }, awaitPromise: true });
      if (r.type === "exception") throw new Error(r.exceptionDetails.text);
      return r.result.type === "undefined" ? undefined : JSON.parse(r.result.value);
    },
    async until(expression, ms = 8000) {
      const end = Date.now() + ms;
      for (;;) {
        const value = await page.eval(expression);
        if (value) return value;
        if (Date.now() > end) throw new Error(`timed out waiting for ${expression}`);
        await new Promise((r) => setTimeout(r, 40));
      }
    },
    /** press("Control", "Alt", "r") holds the first keys while the last is struck. */
    press: (...keys) => {
      const v = keys.map((k) => KEYS[k] ?? k);
      return call("input.performActions", { context, actions: [{ type: "key", id: "k", actions: [
        ...v.map((value) => ({ type: "keyDown", value })), ...v.reverse().map((value) => ({ type: "keyUp", value }))] }] });
    },
    async click(selector) {
      const at = await page.eval(`(() => { const e = document.querySelector(${JSON.stringify(selector)});
        e.scrollIntoView({ block: "nearest" }); const r = e.getBoundingClientRect();
        return [Math.round(r.x + r.width / 2), Math.round(r.y + r.height / 2)]; })()`);
      await call("input.performActions", { context, actions: [{ type: "pointer", id: "m", actions: [
        { type: "pointerMove", x: at[0], y: at[1] }, { type: "pointerDown", button: 0 }, { type: "pointerUp", button: 0 }] }] });
    },
    async screenshot(file) {
      const { data } = await call("browsingContext.captureScreenshot", { context });
      fs.mkdirSync(path.dirname(file), { recursive: true });
      fs.writeFileSync(file, Buffer.from(data, "base64"));
    },
    async close() {
      try { await call("browser.close"); } catch { /* it closes the socket first */ }
      if (child.exitCode === null) {
        const dead = new Promise((r) => child.once("exit", r));
        const timer = setTimeout(() => child.kill("SIGKILL"), 5000);
        await dead;
        clearTimeout(timer);
      }
      fs.rmSync(profile, { recursive: true, force: true });
    },
  };
  return page;
}
