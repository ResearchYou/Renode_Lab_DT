"""checks.table and the wrapper around judge.judge on the committed flown excerpt."""
import gzip
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(ROOT / "trusted" / "native"))
sys.path.insert(0, str(KIT))

import checks  # noqa: E402
import link  # noqa: E402

DATA = Path(__file__).parent / "data"


def excerpt():
    with gzip.open(DATA / "l1s1-excerpt.reader.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    return lines, json.loads((DATA / "l1s1-excerpt.plan.json").read_text())


def test_table_levels_and_weights():
    assert [r["id"] for r in checks.table(1)] == ["build", "host-tests", *link.CHECKS1]
    assert [r["id"] for r in checks.table(2)] == ["build", "host-tests", *link.CHECKS2_ALL]
    assert sum(r["weight"] for r in checks.table(1)) == 26
    assert sum(r["weight"] for r in checks.table(2)) == 43
    for row in checks.table(2):
        assert set(row) == {"id", "title", "group", "weight"}
        assert row["group"] in ("build", "functional", "robustness")


def test_wrapper_passes_the_flown_excerpt():
    lines, plan = excerpt()
    rows, verdict, why = checks.rows(lines, plan)
    assert verdict == "pass" and why == ""
    assert [r["id"] for r in rows] == list(link.CHECKS1)
    assert all(r["ok"] and r["detail"] == "passed" for r in rows)


def test_wrapper_void_on_excerpt_cut_at_100_lines():
    lines, plan = excerpt()
    rows, verdict, why = checks.rows(lines[:100], plan)
    assert verdict == "void" and rows == [] and why


def test_wrapper_failure_detail_names_first_event_and_time():
    lines, plan = excerpt()
    silent = [x for x in lines if " RX " not in x]
    rows, verdict, why = checks.rows(silent, plan)
    assert verdict == "fail" and why == ""
    by_id = {r["id"]: r for r in rows}
    assert by_id["run-completes"]["ok"]
    assert not by_id["framing"]["ok"]
    assert "t=" in by_id["framing"]["detail"]


def test_record_skips_run_completes_and_uses_table_metadata(tmp_path):
    from labkit import Results
    lines, plan = excerpt()
    results = Results("meterlink", "MeterLink")
    verdict, why = checks.record(results, lines, plan, 1)
    assert verdict == "pass" and why == ""
    doc = results.to_dict()
    assert "run-completes" not in [c["id"] for c in doc["checks"]]
    assert len(doc["checks"]) == 8
    assert results.write(tmp_path) == 0


def test_grade_module_imports_and_script_has_end_marker(tmp_path):
    import grade
    elf = tmp_path / "fw.elf"
    elf.write_bytes(b"\x7fELF")
    plan = tmp_path / "plan.txt"
    plan.write_text("end 7900000\n")
    resc = grade.write_script(elf, plan, tmp_path, 7_900_000)
    text = resc.read_text()
    assert "ML_PEER_FINISHED" not in text
    assert "ReaderPeer.cs" in text
    assert "LABKIT-END" in text
    assert text.rstrip().splitlines()[-1] == "quit"


def test_the_platform_banks_the_board_does_not_have_are_taken_away(tmp_path):
    import grade
    import gen_resc
    elf = tmp_path / "fw.elf"
    elf.write_bytes(b"\x7fELF")
    plan = tmp_path / "plan.txt"
    plan.write_text("end 7900000\n")
    scripts = [grade.write_script(elf, plan, tmp_path, 7_900_000).read_text()]
    out = tmp_path / "gen"
    out.mkdir()
    (out / "run.resc").write_text(gen_resc.script(elf=elf, plan=plan, out=out), encoding="ascii")
    scripts.append((out / "run.resc").read_text())
    for text in scripts:
        lines = text.splitlines()
        platform = next(i for i, line in enumerate(lines)
                        if line.startswith("machine LoadPlatformDescription @platforms/"))
        for name in ("fsmcBank1", "rom1", "rom2"):
            assert f"sysbus Unregister sysbus.{name}" in lines
        last = max(lines.index(f"sysbus Unregister sysbus.{name}")
                   for name in ("fsmcBank1", "rom1", "rom2"))
        elf_at = next(i for i, line in enumerate(lines) if "LoadELF" in line)
        assert platform < lines.index("sysbus Unregister sysbus.fsmcBank1") <= last < elf_at


def test_cpu_budget_per_level_and_wall_limit():
    import grade
    assert grade.CPU_BUDGET_S == {1: 150, 2: 280}
    assert grade.WALL_LIMIT_S == 600.0
    for level, budget in grade.CPU_BUDGET_S.items():
        assert 0 < budget < grade.WALL_LIMIT_S, level


def test_k14_run_script_reset_macro_whole_quanta_slices_and_no_busy_limit(tmp_path):
    import gen_resc
    import grade
    elf = tmp_path / "fw.elf"
    elf.write_bytes(b"\x7fELF")
    plan = tmp_path / "plan.txt"
    plan.write_text("end 14300000\n")
    text = grade.write_script(elf, plan, tmp_path, 14_300_000).read_text()
    out = tmp_path / "gen"
    out.mkdir()
    (out / "run.resc").write_text(gen_resc.script(elf=elf, plan=plan, out=out), encoding="ascii")
    other = (out / "run.resc").read_text()
    for script in (text, other):
        lines = script.splitlines()
        elf_at = next(i for i, line in enumerate(lines) if "LoadELF" in line)
        assert lines[elf_at + 1] == ('macro reset "sysbus.cpu VectorTableOffset 0x08000000; '
                                     'sysbus.nvic Frequency 168000000"')
        runs = [line for line in lines if line.startswith('emulation RunFor')]
        assert len(runs) == 10, runs
        assert all("LABKIT-AT" in line for line in lines if "1734" in line or "LABKIT-AT" in line)
        assert any("ExecutedInstructions" in line and "'n0'" in line for line in lines if "LABKIT_AT" in line or "LABKIT-AT" in line or "ExecutedInstructions" in line)
        assert "busy_limit" not in script
        # every slice is a whole number of 100 us quanta; 14310 ms / 10 = 1431 quanta, all 1.431 s here
        assert runs[0] == 'emulation RunFor "00:00:01.431000"'
        assert runs[-1] == 'emulation RunFor "00:00:01.431000"'


def test_grade_points_the_model_at_the_harness_and_passes_the_level_budget(tmp_path, monkeypatch):
    import grade
    assert (grade.HARNESS / "model" / "link.py").is_file()
    assert grade.os.environ["ML_HUB"] == str(grade.HARNESS / "model")
    assert Path(grade.gen_plan.link.__file__).resolve() == (grade.HARNESS / "model" / "link.py").resolve()
    for level in (1, 2):
        monkeypatch.setattr(grade, "LEVEL", level)
        (tmp_path / f"work{level}").mkdir()
        (tmp_path / f"out{level}").mkdir()
        monkeypatch.setattr(grade, "WORK", tmp_path / f"work{level}")
        monkeypatch.setattr(grade, "OUT", tmp_path / f"out{level}")
        monkeypatch.setattr(grade, "write_script", lambda *a, **k: tmp_path / "run.resc")
        seen = {}

        class Stop(Exception):
            pass

        def fake_run(*args, **kwargs):
            seen.update(kwargs)
            raise Stop()

        monkeypatch.setattr(grade, "run_renode", fake_run)
        with pytest.raises(Stop):
            grade.emulate(None, 1)
        assert seen["cpu_budget_s"] == grade.CPU_BUDGET_S[level]
        assert seen["timeout_s"] == 600.0


# ---- lk13: level 1 has once and idle-end (D4) ----
L1_CHECKS = ["framing", "connect", "reads", "split", "sequence", "ignores", "run-completes",
             "once", "idle-end"]
L2_CHECKS = ["framing", "connect", "reads", "split", "sequence", "ignores", "run-completes",
             "long", "frame-size", "window-limit", "window-used", "not-ready", "retransmit",
             "once", "idle-end"]


def test_l1_check_table_gets_once_and_idle_end_same_weights_as_level2():
    assert list(link.CHECKS1) == L1_CHECKS
    assert list(checks.ids(1)) == ["build", "host-tests", *L1_CHECKS]
    assert list(checks.ids(2)) == ["build", "host-tests", *L2_CHECKS]
    t1 = {r["id"]: r for r in checks.table(1)}
    t2 = {r["id"]: r for r in checks.table(2)}
    assert sum(r["weight"] for r in checks.table(1)) == 26
    assert sum(r["weight"] for r in checks.table(2)) == 43
    for cid in ("once", "idle-end"):
        assert t1[cid] == t2[cid]
    assert t1["once"]["weight"] == 2 and t1["idle-end"]["weight"] == 3


def test_level1_probe_refusal_owner_and_silent_fails_not_void():
    plan = link.draw(1, 1)
    silent, _, verdict = link.evaluate(link.fly(plan, "silent"), plan)
    assert verdict == "fail" and silent["once"] and silent["idle-end"]
    no_idle, _, verdict = link.evaluate(link.fly(plan, "no_idle"), plan)
    assert verdict == "fail" and no_idle["idle-end"]
    disc, _, verdict = link.evaluate(link.fly(plan, "disc_ignored"), plan)
    assert verdict == "fail" and disc["connect"] and not disc["idle-end"], disc


def _abort_results(tmp_path, machine, participants=None):
    from labkit import Results, completion
    log = tmp_path / "reader.log"
    log.write_text("100000 STAMP\n", encoding="ascii")
    done = {"exit_code": 154, "end_reached": False, "cpu_exceeded": False, "output_exceeded": False,
            "cpu_abort": {"machine": machine, "pc": "0x60000001",
                          "line": f"[ERROR] {machine or 'cpu'}/cpu: CPU abort"}}
    trusted = [completion.TrustedLog("reader", log, stamp=r"^(\d+) STAMP$", reached=False)]
    if participants is None:
        ended = completion.judge(done, trusted, planned_s=10.0)
    else:
        ended = completion.judge(done, trusted, planned_s=10.0, participants=participants)
    out = tmp_path / "out"
    results = Results("meterlink", "MeterLink: a smart meter's service port", variant="level-1")
    code = ended.stop(results, checks.table(1), out)
    return code, json.loads((out / "results.json").read_text(encoding="ascii")) if (out / "results.json").exists() else results.to_dict()


def test_a_jump_to_nowhere_fails_run_completes_and_names_the_address(tmp_path):
    code, doc = _abort_results(tmp_path, "n0", participants=r"n0")
    assert code == 1
    by_id = {c["id"]: c for c in doc["checks"]}
    assert by_id["run-completes"]["passed"] is False
    assert "0x60000001" in by_id["run-completes"]["detail"]
    assert doc["verdict"] == "fail"


def test_a_jump_to_nowhere_on_a_trusted_machine_is_void(tmp_path):
    code, doc = _abort_results(tmp_path, "reader", participants=r"n0")
    assert code == 3 and doc["verdict"] == "void" and doc["void"] is True
    by_id = {c["id"]: c for c in doc["checks"]}
    assert by_id["run-completes"]["passed"] is None
    assert "reader" in by_id["run-completes"]["detail"] and "0x60000001" in by_id["run-completes"]["detail"]
