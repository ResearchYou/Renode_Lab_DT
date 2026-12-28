// Stands in for nginx.conf + runner.py so the panel can be opened without a container.
// Same paths as ide/nginx.conf: /cp/ (panel), /output/, /spec/, /api/, everything else is the editor.
// The editor is fixtures/editor.html, or a running code-server when `upstream` is given.
import http from "node:http";
import net from "node:net";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
export const PANEL_DIR = path.resolve(HERE, "../../panel");
export const FIXTURES = path.resolve(HERE, "../fixtures");

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css",
  ".json": "application/json", ".md": "text/markdown", ".log": "text/plain", ".txt": "text/plain" };

export const fixture = (name) => fs.readFileSync(path.join(FIXTURES, name), "utf8");

/** Files of one recorded run, as they would lie in /output/. */
export function recorded(name) {
  const dir = path.join(FIXTURES, name);
  return Object.fromEntries(fs.readdirSync(dir).map((f) => [f, fs.readFileSync(path.join(dir, f), "utf8")]));
}

export async function startServer({ panelDir = PANEL_DIR, upstream = null, port = 0 } = {}) {
  const state = { spec: {}, output: {}, run: null, running: false, startedAt: null, stopped: false, exitCode: null,
    lines: [], followers: new Set(), requests: [], attachable: true };

  const send = (res, code, type, body) => {
    res.writeHead(code, { "Content-Type": `${type}; charset=utf-8`, "Cache-Control": "no-cache" });
    res.end(body);
  };
  const emit = (event, data) => {
    if (event !== "done") state.lines.push([event, data]);
    for (const res of state.followers) res.write(`event: ${event}\ndata: ${data}\n\n`);
    if (event === "done") {
      for (const res of state.followers) res.end();
      state.followers.clear();
    }
  };
  const sse = (res) => res.writeHead(200, { "Content-Type": "text/event-stream; charset=utf-8" });

  function finish(code) {
    if (!state.running) return;
    state.running = false;
    state.exitCode = code;
    emit("done", String(code));
  }

  async function play() {
    const run = state.run ?? { lines: [], exit: 0 };
    for (const line of run.lines ?? []) {
      if (!state.running) return;
      if (run.lineDelay) await new Promise((r) => setTimeout(r, run.lineDelay));
      emit("line", line);
    }
    if (run.hold) return; // the test ends it with finish()
    if (run.output) state.output = run.output;
    finish(run.exit ?? 0);
  }

  const server = http.createServer((req, res) => {
    const url = new URL(req.url, "http://x");
    const p = decodeURIComponent(url.pathname);
    state.requests.push(`${req.method} ${p}`);
    if (p === "/api/run" && req.method === "POST") {
      sse(res);
      if (state.running) {
        res.write("event: error\ndata: [ERROR] already running\n\nevent: done\ndata: 1\n\n");
        return res.end();
      }
      Object.assign(state, { running: true, stopped: false, exitCode: null, lines: [], startedAt: Date.now() / 1000 });
      state.followers.add(res);
      return void play();
    }
    if (p === "/api/events" && state.attachable) {
      sse(res);
      for (const [event, data] of state.lines) res.write(`event: ${event}\ndata: ${data}\n\n`);
      if (state.running) state.followers.add(res);
      else res.end(`event: done\ndata: ${state.exitCode ?? 1}\n\n`);
      return;
    }
    if (p === "/api/stop" && req.method === "POST") {
      state.stopped = true;
      setTimeout(() => finish(-15), 50);
      return send(res, 200, "application/json", '{"status":"stopped"}');
    }
    if (p === "/api/status") {
      const now = Date.now() / 1000;
      return send(res, 200, "application/json", JSON.stringify(state.attachable
        ? { running: state.running, elapsed: state.startedAt ? now - state.startedAt : null, exit_code: state.exitCode,
          stopped: state.stopped }
        : { running: state.running }));
    }
    for (const [prefix, files] of [["/spec/", state.spec], ["/output/", state.output]]) {
      if (!p.startsWith(prefix)) continue;
      const name = p.slice(prefix.length);
      if (name === "" && prefix === "/output/") {
        return send(res, 200, "text/html", "<html><head><title>Index of /output/</title></head><body><pre>"
          + Object.keys(files).map((f) => `<a href="${f}">${f}</a> 29-Dec-2026 00:00 ${files[f].length}`).join("\n")
          + "</pre></body></html>");
      }
      return name in files ? send(res, 200, TYPES[path.extname(name)] ?? "application/octet-stream", files[name])
        : send(res, 404, "text/html", "<html><head><title>404 Not Found</title></head><body>404 Not Found</body></html>");
    }
    if (p.startsWith("/cp/")) {
      const file = path.join(panelDir, path.normalize(p.slice(4)));
      return file.startsWith(panelDir) && fs.existsSync(file) && fs.statSync(file).isFile()
        ? send(res, 200, TYPES[path.extname(file)] ?? "application/octet-stream", fs.readFileSync(file))
        : send(res, 404, "text/plain", "404");
    }
    if (upstream) return proxy(req, res);
    return send(res, 200, "text/html", inject(fixture("editor.html")));
  });

  // The one rewriting nginx.conf does: the panel script goes in front of </body>.
  const inject = (html) => html.replaceAll("</body>", '<script src="/cp/panel.js"></script></body>');

  function proxy(req, res) {
    const out = http.request({ host: "127.0.0.1", port: upstream, path: req.url, method: req.method,
      headers: { ...req.headers, "accept-encoding": "" } }, (up) => {
      const headers = { ...up.headers };
      delete headers["content-security-policy"];
      if (!/text\/html/.test(headers["content-type"] ?? "")) {
        res.writeHead(up.statusCode, headers);
        return up.pipe(res);
      }
      const parts = [];
      up.on("data", (d) => parts.push(d)).on("end", () => {
        delete headers["content-length"];
        res.writeHead(up.statusCode, headers);
        res.end(inject(Buffer.concat(parts).toString()));
      });
    });
    out.on("error", () => res.destroy());
    req.pipe(out);
  }
  server.on("upgrade", (req, socket, head) => {
    if (!upstream) return socket.destroy();
    const up = net.connect(upstream, "127.0.0.1", () => {
      up.write(`${req.method} ${req.url} HTTP/1.1\r\n`
        + Object.entries(req.headers).map(([k, v]) => `${k}: ${v}`).join("\r\n") + "\r\n\r\n");
      if (head.length) up.write(head);
      up.pipe(socket).pipe(up);
    });
    up.on("error", () => socket.destroy());
    socket.on("error", () => up.destroy());
  });

  await new Promise((ok) => server.listen(port, "127.0.0.1", ok));
  return { url: `http://127.0.0.1:${server.address().port}/`, state, finish,
    emit: (line) => emit("line", line),
    close: () => new Promise((ok) => { server.closeAllConnections(); server.close(ok); }) };
}
