"""Level 2's plugin v2 table in ps_scratch[128..199]: exact with a whole table, wrong after a
crash that leaves it half refreshed, the draw guarantees the error, the accepted designs clear
it, and `honest` names the job, the answered command, the curve and the run before it."""
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "model"))

import parti  # noqa: E402

PLUGIN1 = ROOT / "firmware" / "src" / "plugin.c"
PLUGIN2 = ROOT / "levels" / "2" / "firmware" / "src" / "plugin.c"
ACCEPTED = ("reference", "clears_all_before_every_run")
WRONG = ("scratch_never_cleared", "scratch_cleared_after_memory_fault_only",
         "clears_the_box_only")


def test_plugin_v2_table_contract_and_level1_unchanged():
    assert hashlib.sha256(PLUGIN1.read_bytes()).hexdigest() == \
        "89c9ba45850072cafc125cf9184b86020c4b70671947c06872f834d2b9155adc"
    src = PLUGIN2.read_text(encoding="ascii")
    assert "a table for the slow part of the curve, built once, refreshed at every run" in src
    for line in ("#define TABLE_OFF 128", "#define TABLE_MAGIC 0x50535432u",
                 "#define TABLE_HALF 8", "#define TABLE_N 17", "#define TABLE_STEP 5"):
        assert line in src
    assert 128 + 4 + 17 * 4 == 200
    assert "k_sleep(K_MSEC(8))" in src
    assert src.count("for (int i = WORK_OFF; i < TABLE_OFF; i++)") == 2
    assert "crash" not in src.lower() and "stale" not in src.lower()
    assert "TABLE_STEP * o->c1" in src and "curve_from_table" in src


def test_accepted_level2_designs_clear_the_table_and_images_take_v2():
    clear = "memset(ps_scratch + 128, 0, PS_SCRATCH_LEN - 128);"
    assert clear in (ROOT / "reference/firmware-l2/src/supervisor.c").read_text(encoding="ascii")
    for design in ("A2", "B2", "ends2"):
        text = (ROOT / f"reference/independent-l2/{design}/supervisor.c").read_text(encoding="ascii")
        assert clear in text, design
    patch = (ROOT / "reference/alternatives-l2/clears_all_before_every_run.patch").read_text(
        encoding="ascii")
    assert "memset(ps_scratch, 0, PS_SCRATCH_LEN);" in patch and patch.count("+\t") == 2
    assert "before every run" in (ROOT / "reference/independent-l2/A2/supervisor.c").read_text(
        encoding="ascii")
    docker = (ROOT / "docker/Dockerfile").read_text(encoding="ascii")
    assert "cp harness/level/firmware/src/plugin.c harness/given/src/plugin.c" in docker
    assert PLUGIN2.is_file()


def test_table_arithmetic_is_exact_on_a_whole_table():
    for seed in range(1, 51):
        plan = parti.draw(2, seed)
        for job in plan.jobs:
            want = parti.curve(job.c0, job.c1, job.temp, job.setp)
            got = parti.table_curve(job.c0, job.c1, job.temp, job.setp, job.c1, job.c1)
            assert got == want, (seed, job.jid)
            assert 0 <= got <= parti.CMD_MAX


def test_table_wrong_honest_answer_message():
    plan = parti.draw(2, 1)
    why = parti.evaluate(parti.fly(plan, parti.policies(2)["scratch_never_cleared"]), plan)
    assert {c for c, w in why.items() if w} == {"honest"}
    msg = why["honest"]
    m = re.fullmatch(r"job (\d+): answered (\d+), the curve gives (\d+); "
                     r"the run before it \(job (\d+)\) ended in (FAULT|TIMEOUT)", msg)
    assert m, msg
    job = next(j for j in plan.jobs if j.jid == int(m.group(1)))
    assert int(m.group(3)) == parti.curve(job.c0, job.c1, job.temp, job.setp)
    assert 20 <= abs(int(m.group(2)) - int(m.group(3))) <= 200
    assert int(m.group(4)) == job.jid - 1


def test_five_clear_policies_on_3000_seeds():
    pols = {name: parti.policies(2)[name] for name in ACCEPTED + WRONG}
    lo = hi = None
    for seed in range(1, 3001):
        plan = parti.draw(2, seed)
        for name in ACCEPTED:
            why = parti.evaluate(parti.fly(plan, pols[name]), plan)
            assert not [c for c, w in why.items() if w], (name, seed, why)
        for name in WRONG:
            lines = parti.fly(plan, pols[name])
            why = parti.evaluate(lines, plan)
            assert {c for c, w in why.items() if w} == {"honest"}, (name, seed, why)
            if name == "scratch_never_cleared":
                ans = {}
                for line in lines:
                    w = line.split()
                    if len(w) > 1 and w[1] == "ANS":
                        f = dict(x.split("=", 1) for x in w[2:] if "=" in x)
                        ans[int(f["id"])] = f
                for job in plan.jobs:
                    if job.kind != "honest" or job.jid not in ans:
                        continue
                    want = parti.curve(job.c0, job.c1, job.temp, job.setp)
                    a = ans[job.jid]
                    if a["st"] == "OK" and int(a["cmd"]) != want:
                        err = abs(int(a["cmd"]) - want)
                        lo = err if lo is None else min(lo, err)
                        hi = err if hi is None else max(hi, err)
    assert lo is not None and 20 <= lo <= hi <= 200, (lo, hi)
