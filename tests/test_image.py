"""What the image holds, and that the harness files it copies are enough to run the grader."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from labkit.matrix import parse_expected

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = (ROOT / "docker" / "Dockerfile").read_text()


def _copies() -> list[tuple[list[str], str]]:
    text = DOCKERFILE.replace("\\\n", " ")
    out = []
    for line in text.splitlines():
        words = line.split()
        if words and words[0] == "COPY" and not words[1].startswith("--from"):
            out.append((words[1:-1], words[-1]))
    return out


def test_no_reference_mutant_or_variant_goes_into_the_image():
    sources = [s for srcs, _ in _copies() for s in srcs]
    assert not [s for s in sources if re.search(r"reference|mutations|variants|tests|docs", s)]
    assert not [s for s in sources if s.rstrip("/") in (".", "trusted", "trusted/tools", "trusted/native")]
    assert "chmod -R go-rwx harness" in DOCKERFILE


def test_the_copied_harness_files_import(tmp_path):
    for sources, dest in _copies():
        if not dest.startswith("harness/"):
            continue
        for source in sources:
            (tmp_path / dest).mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / source, tmp_path / dest)
    tools = tmp_path / "harness/trusted/tools"
    assert (tmp_path / "harness/trusted/renode/TM24.cs").is_file()
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "LABKIT_DIR": str(Path.home() / "Renode_Lab_DT-factory/factory/kit")}
    env.pop("PYTHONPATH", None)
    done = subprocess.run([sys.executable, "-P", "-c",
                           f"import sys; sys.path.insert(0, {str(tools)!r}); import grade, gen_resc; "
                           "print(gen_resc.ROOT)"],
                          cwd="/", env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == str(tmp_path / "harness")


def test_pack_rows_and_trees(tmp_path):
    sys.path.insert(0, str(ROOT / "trusted" / "tools"))
    import pack

    for level, count in ((1, 86), (2, 98)):
        out = tmp_path / f"l{level}"
        assert pack.write_pack(level, out) == count
        rows = [line.split("\t") for line in (out / "ROWS.tsv").read_text().splitlines()[1:]]
        env = {r[0]: r[2] for r in rows}
        expected = parse_expected((ROOT / "trusted/mutations/EXPECTED").read_text(), str(level))
        # every row of EXPECTED is flown, and nothing but the controls beside them
        assert {label.partition("@")[0] for label in env} == set(expected.mutants) | {"reference", "starter"}
        for name, row in expected.mutants.items():
            seeds = (1, 2)
            assert [label for label in env if label.startswith(f"{name}@")] == [f"{name}@s{s}" for s in seeds], name
            switched = name.endswith("_anyway") or name == "silent" or row.declared not in ("solution", "red-team")
            assert all(("TM_RUN_ANYWAY=1" in env[f"{name}@s{s}"]) == switched for s in seeds), name
        assert {"reference@s1", "reference@s2", "reference@s1-again", "starter@s1", "starter@s2"} <= set(env)
        assert env["reference@s1"] == env["reference@s1-again"]
        starter = pack.STARTER[level]
        for name in pack.patched(level):
            # the level's starter tree, the driver alone changed
            changed = [p.relative_to(starter).as_posix() for p in sorted(starter.rglob("*")) if p.is_file()
                       and p.read_bytes() != (out / name / p.relative_to(starter)).read_bytes()]
            assert set(changed) <= {"src/tm24.c"}, (name, changed)
        assert (out / "silent/src/tm24.c").read_bytes() == (ROOT / "firmware/src/tm24.c").read_bytes()
        polling = (out / "polling/src/tm24.c").read_text()
        calls = polling.split("static void spin_until_ms")[1]
        assert "tm24_sleep_" not in polling and "spin_us(3800)" in calls and "spin_until_ms(next_ms)" in calls
        assert 'FAULT PROM\\n");\n\t\treturn;' not in polling and "spin_us(1000)" in calls
        yielded = (out / "poll_yield/src/tm24.c").read_text()
        assert "k_yield()" in yielded and "tm24_sleep_" not in yielded
        jumped = (out / "jump_to_nowhere/src/tm24.c").read_text()
        assert "0x60000001u" in jumped
        for late in ("loop_late", "reset_loop_late"):
            source = (out / f"{late}/src/tm24.c").read_text()
            assert "tm24_uptime_ms()" in source and ("LATE_AT_MS" in source or "RESET_AT_MS" in source)
        clock = (out / "loop_late/src/tm24.c").read_text()
        assert "LATE_AT_MS 6667u" in clock if level == 1 else "LATE_AT_MS 20000u" in clock
        reset = (out / "reset_loop_late/src/tm24.c").read_text()
        assert "0xE000ED0Cu" in reset and "__noinit" in reset
