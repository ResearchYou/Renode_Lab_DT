"""What the image gives a participant's build (uid 65534) to read, from the files that make it,
and that a void run never counts as a killed mutant."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def test_solutions_stay_out_of_the_image() -> None:
    ignored = (REPO / ".dockerignore").read_text().split()
    for name in ("mutations", "test_bmu", "tests", "tools/tests", "tools/host_twin"):
        assert f"trusted/{name}/" in ignored
    final = (REPO / "docker/Dockerfile").read_text().split("\nFROM ")[-1]  # the starter stage is not shipped
    copies = [line.split()[1] for line in final.splitlines() if line.startswith("COPY")]
    assert not [src for src in copies if src.startswith(("reference", "docs", "redteam", "."))]


def test_the_harness_is_closed_to_the_participants_build() -> None:
    dockerfile = (REPO / "docker/Dockerfile").read_text()
    assert "chmod -R go-rwx /workspace/harness" in dockerfile
    script = (REPO / "trusted/tools/run_bms.sh").read_text()
    assert script.index('chmod 0700 "$WORK"') < script.index("build_trusted cmu\n") < script.index("sandbox build --source")


def test_the_image_keeps_what_the_run_needs() -> None:
    ignored = [line.rstrip("/") for line in (REPO / ".dockerignore").read_text().split()]
    for need in ("cmu", "pdu", "common", "tools/run_bms.sh", "tools/gen_resc.py", "tools/lab_results.py",
                 "tools/check_bms.py", "tools/truth.py"):
        assert (REPO / "trusted" / need).exists() and f"trusted/{need}" not in ignored


def test_a_void_run_is_no_killed_mutant(tmp_path: Path) -> None:
    out = tmp_path / "measure_slow/output/output"
    out.mkdir(parents=True)
    (out / "results.json").write_text(json.dumps({
        "void": True, "infrastructure_error": {"text": "no log"}, "run": {"phase_us": 0},
        "checks": [{"id": "measure-rate", "passed": None}]}))
    done = subprocess.run(["sh", REPO / "trusted/tools/run_mutations.sh", "compare", tmp_path],
                          capture_output=True, text=True)
    assert done.returncode == 1 and "VOID measure_slow: no log" in done.stdout
    assert "KILLED" not in done.stdout
