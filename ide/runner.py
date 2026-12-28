#!/usr/bin/env python3
"""
Minimal SSE runner for the challenge IDE.

POST /api/run    — start a run and stream its output (text/event-stream)
GET  /api/events — stream the current run (or the last one) from its first line
POST /api/stop   — stop the running process
GET  /api/status — {"running": bool, "elapsed": s, "exit_code": int, "stopped": bool}

A run belongs to the server, not to the page that started it: its output is kept, so a
page that was reloaded can join it again.
"""

import collections
import http.server
import json
import os
import signal
import subprocess
import threading
import time

COMPOSE_FILE = os.environ.get("RUNNER_COMPOSE_FILE", "/home/coder/docker-compose.yml")
PROJECT_NAME = os.environ.get("COMPOSE_PROJECT_NAME", "")
RUNNER_SERVICE = os.environ.get("RUNNER_SERVICE", "digital-twin")
PORT = int(os.environ.get("RUNNER_PORT", "3001"))
KEEP_EVENTS = 5000  # of one run; older ones are dropped, for memory
IDLE_COMMENT_S = 15  # a quiet stream sends a comment, so that proxies keep it open


# ── Runner ────────────────────────────────────────────────────────


class Run:
    """One run: its process, its output so far and how it ended."""

    def __init__(self):
        self.changed = threading.Condition()
        self.events = collections.deque(maxlen=KEEP_EVENTS)
        self.count = 0  # events ever emitted; the deque holds the last of them
        self.started = time.monotonic()
        self.ended = None
        self.exit_code = None
        self.stopped = False
        self.proc = None

    def emit(self, event, data):
        with self.changed:
            self.events.append((event, data))
            self.count += 1
            self.changed.notify_all()

    def finish(self, exit_code):
        with self.changed:
            self.exit_code = exit_code
            self.ended = time.monotonic()
        self.emit("done", str(exit_code))

    @property
    def running(self):
        return self.ended is None

    def stop(self):
        """Ask the process to end. One that is still being started ends as soon as it exists."""
        with self.changed:
            if not self.running:
                return "not running"
            self.stopped = True
            if self.proc is None:
                return "starting"
            self._terminate()
            return "stopped"

    def _terminate(self):
        try:
            os.killpg(self.proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass

    def execute(self):
        exit_code = 1
        try:
            exit_code = self._execute()
        except Exception as exc:  # the page must always learn that the run is over
            self.emit("error", f"[ERROR] the runner failed: {exc}")
        finally:
            self.finish(exit_code)

    def _execute(self):
        if not os.path.exists(COMPOSE_FILE):
            self.emit("error", f"[ERROR] compose file is not available: {COMPOSE_FILE}")
            return 1
        cmd = ["docker-compose", "-f", COMPOSE_FILE]
        if PROJECT_NAME:
            cmd.extend(["-p", PROJECT_NAME])
        cmd.extend(["run", "--rm", RUNNER_SERVICE])
        self.emit("info", "$ " + " ".join(cmd))
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                bufsize=1,
                start_new_session=True,
            )
        except Exception as exc:
            self.emit("error", f"[ERROR] failed to start: {exc}")
            return 1
        with self.changed:
            self.proc = proc
            if self.stopped:
                self._terminate()
        for line in proc.stdout:
            self.emit("line", line.rstrip("\n"))
        return proc.wait()

    def follow(self, send):
        """Send every kept event and then each new one, until the run is over."""
        seen = 0
        while True:
            with self.changed:
                if seen == self.count:
                    self.changed.wait(IDLE_COMMENT_S)
                fresh = self.count - seen
                batch = list(self.events)[-fresh:] if fresh else []
                seen = self.count
            if not batch:
                send(None, None)
            for event, data in batch:
                send(event, data)
                if event == "done":
                    return


_lock = threading.Lock()
_run = None  # the current run, or the last one


def start_run():
    """Start a run in its own thread; None if one is already going."""
    global _run
    with _lock:
        if _run is not None and _run.running:
            return None
        _run = Run()
        threading.Thread(target=_run.execute, daemon=True).start()
        return _run


def current_run():
    with _lock:
        return _run


# ── HTTP handler ──────────────────────────────────────────────────


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    # ── CORS pre-flight ──
    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        if self.path == "/api/status":
            run = current_run()
            if run is None:
                self._json({"running": False})
                return
            self._json({
                "running": run.running,
                "elapsed": round((run.ended or time.monotonic()) - run.started, 1),
                "exit_code": run.exit_code,
                "stopped": run.stopped,
            })
        elif self.path == "/api/events":
            run = current_run()
            if run is None:
                self._json({"error": "no run yet"}, status=404)
            else:
                self._stream(run)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == "/api/run":
            self._handle_run()
        elif self.path == "/api/stop":
            self._handle_stop()
        else:
            self.send_response(404)
            self.end_headers()

    # ── /api/run, /api/events — SSE stream ──
    def _handle_run(self):
        self._stream(start_run())

    def _stream(self, run):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")  # tell nginx not to buffer SSE
        self._cors()
        self.end_headers()

        def send(event, data):
            text = ": still running\n\n" if event is None else f"event: {event}\ndata: {data}\n\n"
            self.wfile.write(text.encode())
            self.wfile.flush()

        try:
            if run is None:
                send("error", "[ERROR] already running")
                send("done", "1")
            else:
                run.follow(send)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the page is gone; the run goes on

    # ── /api/stop ──
    def _handle_stop(self):
        run = current_run()
        self._json({"status": run.stop() if run else "not running"})

    # ── helpers ──
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _json(self, obj, status=200):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print(
        f"[runner] service={RUNNER_SERVICE!r}  compose_project={PROJECT_NAME!r}",
        flush=True,
    )
    server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    server.serve_forever()
