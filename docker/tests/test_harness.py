"""The blueprint's harness without Docker and Renode: both are replaced by small scripts.

    python3 -m unittest discover -s docker/tests
"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
TEMPLATE = "<script>\n    // __REPORT_DATA_PLACEHOLDER__\n    </script>"

GOOD_UART = "BOOT: RP2040 Digital Twin POC\r\nUART initialized successfully\r\n" + "".join(
    f"[{i * 800000}] LED ON  - cycle {i}\r\n[{i * 800000 + 300000}] LED OFF - cycle {i}\r\n" for i in range(5)
) + "[4000000] TEST COMPLETE\r\n"
GOOD_GPIO = "".join(
    f"12:00:{i // 2:02d}.{i % 2}000 [INFO] sio: [cpu0: 0x1] WriteUInt32 to 0x{(0x14, 0x18)[i % 2]:X} (GPIO), value 0x2000000\n"
    for i in range(10))


class Harness(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.out = self.root / "output"
        self.out.mkdir()
        self.scripts = self.root / "scripts"
        self.scripts.mkdir()
        for name in ("entrypoint.sh", "run_test.sh", "generate_report.py", "checks.py"):
            (self.scripts / name).write_text((SCRIPTS / name).read_text())
            (self.scripts / name).chmod(0o755)
        (self.scripts / "report_template.html").write_text(TEMPLATE)

    def script(self, path, body):
        path.write_text(f"#!/bin/bash\n{body}\n")
        path.chmod(0o755)

    def run_lab(self, build="echo built", uart=GOOD_UART, gpio=GOOD_GPIO):
        """One run. uart=None: the simulator dies before it opens the UART."""
        self.script(self.scripts / "build_firmware.sh", build)
        (self.root / "uart").write_text(uart or "", newline="")
        (self.root / "gpio").write_text(gpio)
        copy = f'cp "{self.root}/uart" "{self.out}/uart_output.txt"; cp "{self.root}/gpio" "{self.out}/renode.log"'
        self.script(self.root / "renode", "exit 1" if uart is None else copy)
        done = subprocess.run([self.scripts / "entrypoint.sh"], text=True, capture_output=True, env={
            **os.environ, "PATH": f"{self.root}:{os.environ['PATH']}", "SCRIPTS": str(self.scripts), "OUTPUT_DIR": str(self.out)})
        document = json.loads((self.out / "results.json").read_text())
        return done.returncode, document, done.stdout

    def report(self):
        html = (self.out / "report.html").read_text()
        self.assertEqual(html.count("</script>"), 1)
        return json.loads(html.split("window.__REPORT_DATA__ = ")[1].rsplit(";\n", 1)[0])

    def test_good_firmware_passes(self):
        code, document, output = self.run_lab()
        self.assertEqual((code, document["verdict"]), (0, "pass"), output)
        self.assertTrue(all(c["passed"] for c in document["checks"]), document["checks"])
        self.assertEqual(len(document["checks"]), 7)
        self.assertTrue(self.report()["all_pass"])

    def test_silent_firmware_still_gets_a_report_with_reasons(self):
        code, document, _ = self.run_lab(uart="", gpio="")
        self.assertEqual((code, document["verdict"]), (1, "fail"))
        self.assertEqual(document["checks"][0]["detail"], "The firmware printed nothing on the UART.")
        self.assertTrue(all(c["detail"] for c in document["checks"] if not c["passed"]))
        self.assertEqual(self.report()["waveform_b64"], "")

    def test_a_wrong_line_is_named_beside_the_expected_one(self):
        _, document, _ = self.run_lab(uart=GOOD_UART.replace("TEST COMPLETE", "done"))
        (failed,) = [c for c in document["checks"] if not c["passed"]]
        self.assertEqual(failed["id"], "test-complete")
        self.assertIn("The last line printed is: [4000000] done", failed["detail"])

    def test_a_pin_that_contradicts_the_log_is_told_but_does_not_fail_the_run(self):
        code, document, output = self.run_lab(gpio="")
        self.assertEqual((code, document["passed"]), (0, True))
        self.assertIn("[WARN] The pin does what the log says: Change 1", output)
        self.assertEqual(self.report()["verdict"], "pass")

    def test_failed_build_replaces_the_result_of_the_run_before(self):
        self.run_lab()
        code, document, _ = self.run_lab(build="echo \"main.c:9:5: error: 'x' undeclared\"; exit 2")
        self.assertEqual((code, document["verdict"], document["build"]["ok"]), (1, "fail", False))
        self.assertEqual(document["build"]["errors"], ["main.c:9:5: error: 'x' undeclared"])
        self.assertFalse((self.out / "uart_output.txt").exists())
        self.assertFalse(self.report()["all_pass"])

    def test_a_simulator_that_never_started_does_not_count(self):
        code, document, output = self.run_lab(uart=None)
        self.assertEqual((code, document["verdict"], document["void"]), (3, "void", True))
        self.assertIn("DOES NOT COUNT", output)

    def test_output_of_the_firmware_cannot_break_the_report(self):
        self.run_lab(uart=GOOD_UART + "</script><script>alert(1)</script>\n")
        self.assertIn("</script><script>alert(1)", self.report()["raw_uart"])


if __name__ == "__main__":
    unittest.main()
