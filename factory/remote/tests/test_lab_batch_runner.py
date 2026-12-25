"""The in-pod runner of `lab batch`, run on this host with fake entrypoints."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

RUNNER = Path(__file__).resolve().parents[1] / "lab-batch-runner.py"

# Reads the firmware's `behave` file like an entrypoint that builds and grades the tree.
ENTRYPOINT = r"""#!/bin/bash
echo "entrypoint of $(cat behave.txt 2>/dev/null) phase=${PHASE:-unset} run=${LAB_RUN_ID:-}"
result() { printf '{"passed": %s, "verdict": "%s", "checks": [{"id": "boot", "passed": true}, {"id": "limit", "passed": %s}]}' "$1" "$2" "$1" > "$OUT/results.json"; echo report > "$OUT/report.html"; }
ls "$SCRATCH" > "$OUT/scratch-seen.txt"
ls "$OUT" | grep -q results.json && echo STALE
touch "$SCRATCH/left-behind"
case "$(cat "$FW/behave")" in
  pass) result true pass; exit 0 ;;
  fail) result false fail; exit 1 ;;
  void) mkdir "$SCRATCH/run"; echo "last words" > "$SCRATCH/run/console.log"; echo quit > "$SCRATCH/run/run.resc"
        ln -s "$DAEMON.secret" "$SCRATCH/run/link.log"; mkfifo "$SCRATCH/run/pipe.log"; touch "$SCRATCH/run/fw.elf"
        mkdir "$SCRATCH/b"; touch "$SCRATCH/b/CMakeCache.txt"; echo why > "$SCRATCH/b/build.log"
        echo "the log of Renode" > "$OUT/renode.log"; echo '{"passed": false, "void": true, "checks": [{"id": "limit", "passed": null}]}' > "$OUT/results.json"; exit 3 ;;
  crash) echo dying; exit 7 ;;
  lie) result true pass; exit 1 ;;
  hang) result true pass; sleep 300 ;;
  daemon) (setsid sleep 300 & echo $! > "$DAEMON"); result true pass; exit 0 ;;
esac
"""


def load():
    spec = importlib.util.spec_from_file_location("lab_batch_runner", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Pod:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.pack, self.fw = root / "pack", root / "firmware"
        self.out, self.scratch = root / "output", root / "scratch"
        for directory in (self.pack, self.fw, self.out, self.scratch):
            directory.mkdir()
        (self.fw / "starter.c").write_text("image starter")
        (self.scratch / "image-file").write_text("")
        (root / "entry.sh").write_text(ENTRYPOINT)

    def tree(self, name: str, behave: str) -> None:
        (self.pack / name).mkdir(parents=True)
        (self.pack / name / "CMakeLists.txt").write_text("")
        (self.pack / name / "behave").write_text(behave)

    def run(self, rows: str, *extra: str) -> subprocess.CompletedProcess:
        (self.root / "rows.tsv").write_text(rows)
        env = dict(os.environ, FW=str(self.fw), OUT=str(self.out), SCRATCH=str(self.scratch),
                   DAEMON=str(self.root / "daemon.pid"))
        return subprocess.run(
            [sys.executable, str(RUNNER), "--rows", str(self.root / "rows.tsv"), "--pack", str(self.pack),
             "--cmd", f"bash {self.root / 'entry.sh'}", "--firmware", str(self.fw), "--output", str(self.out),
             "--scratch", str(self.scratch), "--cgroup", str(self.root / "cgroup"), "--id", "t1", *extra],
            capture_output=True, text=True, env=env, timeout=60)

    def table(self) -> dict[str, list[str]]:
        lines = (self.out / "batch" / "table.tsv").read_text().splitlines()
        assert lines[0].split("\t") == list(load().COLUMNS)
        return {line.split("\t")[0]: line.split("\t")[1:] for line in lines[1:]}


@pytest.fixture
def pod(tmp_path: Path) -> Pod:
    return Pod(tmp_path)


def test_every_row_is_recorded_and_a_bad_one_does_not_end_the_batch(pod: Pod) -> None:
    for kind in ("pass", "fail", "void", "crash", "lie"):
        pod.tree(kind, kind)
    done = pod.run("# comment\n\n" + "".join(f"{k}\t{k}\n" for k in ("crash", "fail", "void", "lie"))
                   + "pass\tpass\tPHASE=131\n")
    assert done.returncode == 0, done.stderr
    table = pod.table()
    assert {label: row[:3] for label, row in table.items()} == {
        "crash": ["7", "crash", "-"],
        "fail": ["1", "fail", "limit"],
        "void": ["3", "void", "-"],
        "lie": ["1", "inconsistent", "-"],
        "pass": ["0", "pass", "-"],
    }
    assert list(table) == ["crash", "fail", "void", "lie", "pass"]
    saved = pod.out / "batch" / "pass"
    assert json.loads((saved / "results.json").read_text())["passed"] is True
    assert (saved / "report.html").is_file()
    assert "phase=131 run=t1/pass" in (saved / "log.txt").read_text()
    assert "phase=unset" in (pod.out / "batch" / "fail" / "log.txt").read_text()
    assert not (pod.out / "batch" / "crash" / "results.json").exists()  # none of an earlier row either
    marked = [line for line in done.stdout.splitlines() if line.startswith("@@LAB_BATCH_ROW@@ ")]
    assert len(marked) == 5


def test_a_row_sees_nothing_of_the_row_before(pod: Pod) -> None:
    pod.tree("a", "pass")
    (pod.pack / "a" / "only-in-a.c").write_text("")
    pod.tree("b", "crash")
    assert pod.run("a\ta\nb\tb\n", "--full-output").returncode == 0
    assert sorted(p.name for p in pod.fw.iterdir()) == ["CMakeLists.txt", "behave"]
    for label in "ab":
        assert (pod.out / "batch" / label / "output" / "scratch-seen.txt").read_text() == "image-file\n"
        assert "STALE" not in (pod.out / "batch" / label / "log.txt").read_text()
    assert [p.name for p in pod.out.iterdir()] == ["batch"]


def test_overlay_replaces_adds_and_deletes(pod: Pod) -> None:
    pod.tree("base", "fail")
    (pod.pack / "base" / "gone.c").write_text("")
    overlay = pod.pack / "overlay" / "m"
    (overlay / "src").mkdir(parents=True)
    (overlay / "behave").write_text("pass")
    (overlay / "src" / "new.c").write_text("")
    (overlay / ".lab-delete").write_text("gone.c\n")
    assert pod.run("m\tbase=base overlay=overlay/m\nref\tbase\n").returncode == 0
    table = pod.table()
    assert (table["m"][1], table["ref"][1]) == ("pass", "fail")
    assert sorted(str(p.relative_to(pod.fw)) for p in pod.fw.rglob("*")) == ["CMakeLists.txt", "behave", "gone.c"]  # the base row is untouched by m
    runner = load()
    runner.install_firmware(pod.pack, runner.parse_rows("m\tbase=base overlay=overlay/m")[0], pod.fw)
    assert sorted(str(p.relative_to(pod.fw)) for p in pod.fw.rglob("*")) == [
        "CMakeLists.txt", "behave", "src", "src/new.c"]


def test_a_hanging_row_times_out_and_the_next_one_runs(pod: Pod) -> None:
    pod.tree("hang", "hang")
    pod.tree("pass", "pass")
    done = pod.run("hang\thang\npass\tpass\n", "--row-timeout", "1")
    assert done.returncode == 0
    table = pod.table()
    assert table["hang"][:3] == ["137", "timeout", "-"]
    assert table["pass"][1] == "pass"


def test_rows_the_budget_does_not_reach_are_not_run_and_the_batch_says_so(pod: Pod) -> None:
    pod.tree("hang", "hang")
    pod.tree("pass", "pass")
    done = pod.run("hang\thang\npass\tpass\n", "--budget", "6", "--row-timeout", "100")
    assert done.returncode == 4
    table = pod.table()
    assert table["hang"][1] == "not-run"  # cut by the budget, not by its own limit
    assert table["pass"] == ["-", "not-run", "-", "-", "-"]


def test_a_daemon_of_a_row_is_killed(pod: Pod) -> None:
    pod.tree("daemon", "daemon")
    assert pod.run("daemon\tdaemon\n").returncode == 0
    pid = int((pod.root / "daemon.pid").read_text())
    time.sleep(0.1)
    assert not Path(f"/proc/{pid}").exists()


def test_peak_memory_leaves_out_the_file_cache(tmp_path: Path) -> None:
    (tmp_path / "memory.current").write_text("300\n")
    (tmp_path / "memory.stat").write_text("anon 1\ninactive_file 100\nactive_file 5\n")
    runner = load()
    assert runner.memory_now(tmp_path) == 200
    assert runner.memory_now(tmp_path / "none") is None


@pytest.mark.parametrize("line, message", [
    ("a b\tt", "bad label"),
    ("../x\tt", "bad label"),
    ("a", "need label"),
    ("a t PHASE=1", "need label"),
    ("a\tmissing", "no directory"),
    ("a\t../t", "inside the pack"),
    ("a\toverlay=t", "no base"),
    ("a\tbase=t overlay", "tree must be"),
    ("a\tt\tPHASE", "KEY=VALUE"),
    ("a\tnested", "image's starter"),
    ("# nothing", "no rows"),
])
def test_bad_rows_are_refused_before_anything_runs(pod: Pod, line: str, message: str) -> None:
    pod.tree("t", "pass")
    pod.tree("nested/t", "pass")  # the tree one level too deep: what gt20's prepare script made
    done = pod.run(line + "\n")
    assert done.returncode == 2
    assert message in done.stderr
    assert not (pod.out / "batch").exists()


def test_duplicate_labels_are_refused() -> None:
    runner = load()
    with pytest.raises(runner.BadRows, match="line 2.*used twice"):
        runner.parse_rows("a\tt\na\tt\n")


def test_merge_takes_a_dead_pods_rows_from_its_log(tmp_path: Path, capsys) -> None:
    runner = load()
    rows = runner.parse_rows("a\tt\nb\tt\nc\tt\nd\tt\n")
    (tmp_path / "p1/output/batch/a").mkdir(parents=True)
    (tmp_path / "p1/output/batch/table.tsv").write_text(
        "\t".join(runner.COLUMNS) + "\na\t0\tpass\t-\t9\t-\nc\t1\tfail\tx\t9\t-\n")
    # firmware output that imitates a table line in a row's own log is not a result
    (tmp_path / "p1/output/batch/a/log.txt").write_text("@@LAB_BATCH_ROW@@ d\t0\tpass\t-\t1\t-\n")
    (tmp_path / "p2").mkdir()
    (tmp_path / "p2/log.txt").write_text("noise\n@@LAB_BATCH_ROW@@ b\t0\tpass\t-\t9\t-\nKilled\n")
    assert runner.merge(rows, tmp_path) == 4
    lines = (tmp_path / "table.tsv").read_text().splitlines()[1:]
    assert [line.split("\t")[:3] for line in lines] == [
        ["a", "0", "pass"], ["b", "0", "pass"], ["c", "1", "fail"], ["d", "-", "not-run"]]
    assert "1 of 4 rows were not run" in capsys.readouterr().err


def test_split_deals_every_row_once(tmp_path: Path) -> None:
    runner = load()
    text = "# c\na\tt\nb\tt\n\nc\tt\n"
    runner.split(text, runner.parse_rows(text), 2, tmp_path)
    assert (tmp_path / "1.tsv").read_text() == "a\tt\nc\tt\n"
    assert (tmp_path / "2.tsv").read_text() == "b\tt\n"


def test_a_row_that_judged_nothing_keeps_its_logs(pod: Pod) -> None:
    """yk17 counter_not_restored@s2: void, once in 200 rows, and its console log was gone."""
    (pod.root / "daemon.pid.secret").write_text("not the row's to read")
    for name in ("void", "pass", "fail", "crash"):
        pod.tree(name, name)
    pod.run("".join(f"{name}\t{name}\n" for name in ("void", "pass", "fail", "crash")))
    batch = pod.out / "batch"
    assert {name: row[1] for name, row in pod.table().items()} == {n: n for n in ("void", "pass", "fail", "crash")}
    kept = batch / "void" / "evidence"
    assert (kept / (pod.scratch / "run/console.log").relative_to("/")).read_text() == "last words\n"
    assert (kept / (pod.out / "renode.log").relative_to("/")).read_text() == "the log of Renode\n"
    names = {path.name for path in kept.rglob("*") if path.is_file()}
    assert {"console.log", "renode.log", "run.resc", "build.log"} <= names
    assert not names & {"link.log", "pipe.log", "fw.elf", "CMakeCache.txt"}
    assert not (batch / "pass/evidence").exists() and not (batch / "fail/evidence").exists()
    assert (batch / "crash/evidence").is_dir()


def test_long_evidence_keeps_its_beginning_and_its_end(tmp_path: Path) -> None:
    module = load()
    run = tmp_path / "run"
    run.mkdir()
    (run / "console.log").write_bytes(b"first\n" + b"x" * (module.EVIDENCE_HEAD + module.EVIDENCE_TAIL) + b"\nEND\n")
    module.keep_evidence([run], tmp_path / "kept")
    data = (tmp_path / "kept" / (run / "console.log").relative_to("/")).read_bytes()
    assert data.startswith(b"first\n") and data.endswith(b"\nEND\n") and b"[lab-batch: 11 bytes left out]" in data
    assert len(data) < module.EVIDENCE_HEAD + module.EVIDENCE_TAIL + 100
