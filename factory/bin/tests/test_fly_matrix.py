"""fly-matrix with a stand-in for `lab`: what it builds, in which order it flies, and when it stops."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

BIN = Path(__file__).resolve().parents[1]
KIT = BIN.parent / "kit"
LAB = """#!/bin/bash
echo "$*" >> "$CALLS"
[ "$1" = build ] && { cat "$2/version"; exit 0; }
while [ $# -gt 1 ]; do case $1 in --rows) rows=$2 ;; --out) out=$2 ;; esac; shift; done
mkdir -p "$out"
{ printf 'label\\texit\\tverdict\\tfailed\\tseconds\\tpeak_mib\\n'
  cut -f1 "$rows" | while read -r l; do
    v=pass; f=-
    case $l in broken*|starter*) v=fail; f=works ;; esac
    [ "$l" = "$FAILS" ] && { v=fail; f=works; }
    n=$((n + 1)); case $out in *-rest*) [ "$n" -gt "${REACH:-99}" ] && v=not-run && f=- ;; esac
    printf '%s\\t0\\t%s\\t%s\\t1\\t1\\n' "$l" "$v" "$f"
  done; } > "$out/table.tsv"
"""


@pytest.fixture
def flight(tmp_path):
    (tmp_path / "bin").mkdir()
    shutil.copy(BIN / "fly-matrix", tmp_path / "bin/fly-matrix")
    (tmp_path / "bin/lab").write_text(LAB)
    (tmp_path / "bin/lab").chmod(0o755)
    (tmp_path / "kit").symlink_to(KIT)
    work = tmp_path / "work"
    work.mkdir()
    (work / "version").write_text("committed\n")
    git = ["git", "-C", str(work), "-c", "user.name=t", "-c", "user.email=t@example.org"]
    for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "one"]):
        subprocess.run([*git, *args], check=True)
    (work / "version").write_text("only in the worktree\n")
    for level in (1, 2):
        for tree in ("tree", "other"):
            (tmp_path / f"pack/l{level}/{tree}").mkdir(parents=True)
            (tmp_path / f"pack/l{level}/{tree}/CMakeLists.txt").touch()
        (tmp_path / f"pack/l{level}/ROWS.tsv").write_text(
            "".join(f"{label}\ttree\tSEED=1\n" for label in ("reference@s1", "reference@s1-again", "starter", "broken@s1")))

    def go(fails="", *more):
        out = tmp_path / "out"
        env = {**os.environ, "CALLS": str(tmp_path / "calls"), "FAILS": fails}
        done = subprocess.run([str(tmp_path / "bin/fly-matrix"), "--worktree", str(work), "--commit", "HEAD", "--name", "x", "--tag", "t1",
                               "--pack", str(tmp_path / "pack"), "--out", str(out), *more], env=env, capture_output=True, text=True)
        calls = (tmp_path / "calls").read_text().splitlines() if (tmp_path / "calls").exists() else []
        log = (out / "orch.log").read_text() if (out / "orch.log").exists() else ""
        return done, calls, log, out

    return go


def test_it_builds_the_commit_flies_first_rows_first_and_compares(flight):
    done, calls, log, out = flight()
    assert done.returncode == 0, done.stderr
    assert [c.split()[0] for c in calls] == ["build"] * 2 + ["batch"] * 4
    assert (out / "build-l1.log").read_text() == "committed\n" and "--build-arg LAB_LEVEL=2" in calls[1]
    assert all("first" in c for c in calls[2:4]) and all("rest" in c for c in calls[4:])
    assert (out / "first-l1.tsv").read_text().count("\n") == 3 and (out / "rest-l1.tsv").read_text().startswith("broken@s1")
    assert "compare l1 rc=" in log and log.rstrip().endswith("done")


def test_a_reference_that_fails_stops_the_flight(flight):
    done, calls, log, _ = flight("reference@s1-again")
    assert done.returncode == 1 and not any("rest" in c for c in calls) and "did not pass: stop" in log


def test_wrong_usage_and_a_second_flight_into_one_directory_are_refused(flight):
    done, calls, _, _ = flight("", "--pakc", "x")
    assert done.returncode == 2 and not calls and "unknown option --pakc" in done.stderr
    assert flight()[0].returncode == 0
    done, _, _, _ = flight()
    assert done.returncode == 2 and "one flight, one directory" in done.stderr


@pytest.mark.parametrize("rows,said", (
    (("reference@s1\ttree\tSEED=1", "reference@s1-again\ttree\tSEED=1", "broken@s1\ttree\tSEED=1"), "no starter row in"),
    (("reference@s1\ttree\tSEED=1", "reference@s2\ttree\tSEED=2", "starter\ttree\tSEED=1"), "no row reference@X-again"),
    (("reference@s1\ttree\tSEED=1", "reference@s1-again\ttree\tSEED=2", "starter\ttree\tSEED=1"), "no row reference@X-again"),
    (("reference@s1\ttree\tSEED=1", "reference@s1-again\tother\tSEED=1", "starter\ttree\tSEED=1"), "no row reference@X-again")))
def test_a_pack_without_its_control_rows_does_not_fly(flight, tmp_path, rows, said):
    """ud16 flew 140 rows and gt28 nearly did before a missing starter or pair was noticed."""
    (tmp_path / "pack/l2/ROWS.tsv").write_text("# label\ttree\tenvironment\n" + "\n".join(rows) + "\n")
    done, calls, _, _ = flight()
    assert done.returncode == 2 and not calls and said in done.stderr and "pack/l2" in done.stderr


def test_a_scenario_may_have_one_expected_file_a_level(flight, tmp_path):
    work = tmp_path / "work"
    for level, name in ((1, "broken"), (2, "only_at_two")):
        (work / f"EXPECTED_L{level}").write_text(f"{name}: always=works sometimes=-\n")
    git = ["git", "-C", str(work), "-c", "user.name=t", "-c", "user.email=t@example.org"]
    subprocess.run([*git, "add", "EXPECTED_L1", "EXPECTED_L2"], check=True)
    subprocess.run([*git, "commit", "-qm", "two"], check=True)
    done, _, _, out = flight("", "--expected", "EXPECTED_L{level}")
    assert done.returncode == 0, done.stderr
    assert "only_at_two" in (out / "compare-l2.txt").read_text() and "only_at_two" not in (out / "compare-l1.txt").read_text()


def test_a_tree_without_a_build_file_does_not_fly(flight, tmp_path):
    """gv07: `lab batch` refused the whole file for it, half an hour into the flight."""
    (tmp_path / "pack/l2/tree/CMakeLists.txt").unlink()
    done, calls, _, _ = flight()
    assert done.returncode == 2 and not calls and "no CMakeLists.txt or Makefile at the top of: tree" in done.stderr


def test_rows_a_pod_did_not_reach_fly_in_the_next_batch(flight, tmp_path, monkeypatch):
    """ps23: 156 rows of nine minutes in one pod; after twelve hours 80 of them were left."""
    with (tmp_path / "pack/l2/ROWS.tsv").open("a") as rows:
        rows.write("".join(f"broken@s{n}\ttree\tSEED={n}\n" for n in (2, 3, 4, 5)))
    monkeypatch.setenv("REACH", "2")
    done, calls, log, out = flight()
    assert done.returncode == 0, done.stderr
    labels = [[line.split("\t")[0] for line in (out / f"{part}-l2.tsv").read_text().splitlines()] for part in ("rest", "rest2", "rest3")]
    assert labels == [[f"broken@s{n}" for n in range(a, 6)] for a in (1, 3, 5)]
    assert not (out / "rest2-l1.tsv").exists() and "start l2-rest3 1 rows" in log
    assert "not-run" not in (out / "compare-l2.txt").read_text()


def test_a_batch_that_flies_nothing_is_not_tried_for_ever(flight, monkeypatch):
    monkeypatch.setenv("REACH", "0")
    _, calls, log, _ = flight()
    assert sum("rest" in c for c in calls) == 2 and "flew none of its 1 rows" in log and log.rstrip().endswith("done")
