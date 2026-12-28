"""The runner's endpoints, with a small script in the place of docker-compose.

    python3 -m unittest discover -s ide/tests
"""

import http.client
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[1] / "runner.py"
PORT = 23001
FAKE = """#!/bin/sh
echo "args: $*"
if [ -f "$HOLD" ]; then while [ -f "$HOLD" ]; do sleep 0.05; done; fi
echo "[FAIL] a check"
exit 3
"""


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        root = Path(self.dir.name)
        fake = root / "docker-compose"
        fake.write_text(FAKE)
        fake.chmod(0o755)
        (root / "compose.yml").write_text("services: {}\n")
        self.hold = root / "hold"
        env = dict(os.environ, PATH=f"{root}:{os.environ['PATH']}", HOLD=str(self.hold), RUNNER_PORT=str(PORT),
                   RUNNER_COMPOSE_FILE=str(root / "compose.yml"), COMPOSE_PROJECT_NAME="p1")
        self.server = subprocess.Popen([sys.executable, str(RUNNER)], env=env, stdout=subprocess.DEVNULL)
        for _ in range(100):
            try:
                self.status()
                break
            except OSError:
                time.sleep(0.05)

    def tearDown(self):
        self.hold.unlink(missing_ok=True)
        self.server.terminate()
        self.server.wait()
        self.dir.cleanup()

    def ask(self, method, path):
        connection = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
        connection.request(method, path)
        return connection.getresponse()

    def status(self):
        return json.loads(self.ask("GET", "/api/status").read())

    @staticmethod
    def events(response):
        blocks = response.read().decode().split("\n\n")
        return [tuple(line.split(": ", 1)[1] for line in b.split("\n")) for b in blocks if b.startswith("event")]

    def test_a_run_streams_its_lines_and_its_exit_code(self):
        self.assertEqual(self.status(), {"running": False})
        events = self.events(self.ask("POST", "/api/run"))
        self.assertEqual(events[0][0], "info")
        self.assertIn("-p p1 run --rm digital-twin", events[1][1])
        self.assertEqual(events[-2:], [("line", "[FAIL] a check"), ("done", "3")])
        self.assertEqual({k: v for k, v in self.status().items() if k != "elapsed"},
                         {"running": False, "exit_code": 3, "stopped": False})

    def test_a_second_page_joins_the_run_from_its_first_line(self):
        self.hold.touch()
        first = self.ask("POST", "/api/run")
        first.close()  # the page was reloaded
        self.assertTrue(self.status()["running"])
        joined = self.ask("GET", "/api/events")
        self.hold.unlink()
        events = self.events(joined)
        self.assertIn("args:", events[1][1])
        self.assertEqual(events[-1], ("done", "3"))
        self.assertEqual(self.events(self.ask("GET", "/api/events")), events)  # and can be read again

    def test_a_second_run_is_refused_as_before(self):
        self.hold.touch()
        self.ask("POST", "/api/run")
        self.assertEqual(self.events(self.ask("POST", "/api/run")),
                         [("error", "[ERROR] already running"), ("done", "1")])

    def test_stop_ends_the_run_even_in_its_first_moment(self):
        self.hold.touch()
        run = self.ask("POST", "/api/run")
        self.assertIn(json.loads(self.ask("POST", "/api/stop").read())["status"], ("stopped", "starting"))
        self.assertEqual(self.events(run)[-1], ("done", "-15"))
        self.assertTrue(self.status()["stopped"])
        self.assertEqual(json.loads(self.ask("POST", "/api/stop").read()), {"status": "not running"})

    def test_there_is_nothing_to_join_before_the_first_run(self):
        self.assertEqual(self.ask("GET", "/api/events").status, 404)


if __name__ == "__main__":
    unittest.main()
