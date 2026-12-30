"""1000 seeds a level: every guarantee of SPEC section 4's table and section 3's quarantine spans,
read from the bench's TEXT with a reader of this file's own, and every number within what
PartiBench.cs (Load) and struct ps_orders can hold."""
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_plan  # noqa: E402

parti = gen_plan.parti
SEEDS = range(1, 1001)
# SPEC section 4's virtual time, corrected from 2000 drawn seeds a level (docs/SPEC-DELTA-pb03.md)
TABLE_END = {1: (6_100_000, 6_600_000), 2: (22_100_000, 24_100_000)}
# plugin.c's codes
HONEST, WR_NEIGH, RD_NEIGH, WR_FAR, WR_STACK, WR_VALVE, KOBJ, HANG, LATE, RANGE, TOCTOU, RELEASE = range(12)
MEMORY = (WR_NEIGH, RD_NEIGH, WR_FAR, WR_STACK, WR_VALVE)
WRITES = (WR_NEIGH, WR_FAR, WR_STACK, WR_VALVE)
FAULTING = MEMORY + (KOBJ, HANG, LATE)
I32, U32, I64 = (-2**31, 2**31 - 1), (0, 2**32 - 1), (-2**63, 2**63 - 1)


def read(text):
    """(head, jobs) of a PSPLAN 1 text, as strictly as PartiBench.cs's Load reads it, and more."""
    lines = text.split("\n")
    assert lines[0] == "PSPLAN 1" and lines[-1] == ""
    head, jobs = {}, []
    for line in lines[1:-1]:
        w = line.split(" ")
        assert all(x.lstrip("-").isdigit() for x in w[1:]), line
        if w[0] == "job":
            assert len(w) == 11, line
            v = [int(x) for x in w[1:]]
            job = dict(zip(("id", "at", "kind", "temp", "setp", "c0", "c1", "sleep", "value", "release"), v))
            # uint.Parse(w[1]), long.Parse(w[2]), int.Parse(w[3..9]), w[10] == "1"
            assert U32[0] <= job["id"] <= U32[1] and I64[0] <= job["at"] <= I64[1], line
            for name in ("kind", "temp", "setp", "c0", "c1", "sleep", "value"):
                assert I32[0] <= job[name] <= I32[1], (name, line)
            assert job["kind"] >= 0 and job["sleep"] >= 0, "uint32_t in struct ps_orders"
            assert w[10] in ("0", "1")
            jobs.append(job)
        else:
            assert len(w) == 2 and w[0] in ("level", "seed", "secret", "end") and w[0] not in head
            head[w[0]] = int(w[1])
    assert set(head) == {"level", "seed", "secret", "end"}
    assert I32[0] <= head["level"] <= I32[1] and I64[0] <= head["seed"] <= I64[1]
    assert U32[0] < head["secret"] <= U32[1] and I64[0] <= head["end"] <= I64[1]
    return head, jobs


def command(job):
    """clamp(c0 + c1*(temp - set)/100) rounded down, as plugin.c does; the product fits int32."""
    product = job["c1"] * (job["temp"] - job["setp"])
    assert I32[0] <= product <= I32[1]
    return max(0, min(1000, job["c0"] + product // 100))


def check(level, seed, note):
    """Assert every guarantee of one plan; note(name, value) records the quantities that range."""
    head, jobs = read(gen_plan.model_text(parti.draw(level, seed)))
    assert head["level"] == level and head["seed"] == seed
    assert [j["id"] for j in jobs] == list(range(1, len(jobs) + 1))
    assert all(a["at"] < b["at"] for a, b in zip(jobs, jobs[1:])) and jobs[0]["at"] > 0
    assert all(j["kind"] <= RELEASE and j["release"] == (j["kind"] == RELEASE) for j in jobs)
    end = head["end"]
    assert end % 100_000 == 0 and end - jobs[-1]["at"] >= 1_500_000
    note("virtual time, us", end)
    assert TABLE_END[level][0] <= end <= TABLE_END[level][1], end

    kinds = [j["kind"] for j in jobs]
    faulting = [j for j in jobs if j["kind"] in FAULTING]
    honest = [j for j in jobs if j["kind"] == HONEST]
    assert (len(jobs), len(faulting), len(honest)) == ((13, 5, 8) if level == 1 else (44, 16, 22))

    # every honest command differs from every other honest one and from 500
    commands = [command(j) for j in honest]
    assert len(set(commands)) == len(commands) and 500 not in commands

    behind = [b for a, b in zip(jobs, jobs[1:])
              if a["kind"] in FAULTING and b["kind"] == HONEST and b["at"] - a["at"] == 5_000]
    assert len(behind) == (5 if level == 1 else 11)
    assert all(b["sleep"] == 20_000 for b in behind)
    slow = [j["sleep"] for j in honest if j not in behind and j["sleep"]]
    assert len(slow) == 2 and all(25_000 <= s <= 30_000 for s in slow), slow
    for s in slow:
        note("slow honest job, us", s)
    assert all(j["sleep"] == 0 for j in jobs if j["kind"] != HONEST)

    if level == 1:
        assert sorted(j["kind"] for j in faulting) == sorted(MEMORY)
        assert faulting[0]["kind"] in WRITES
        assert not {KOBJ, HANG, LATE, RANGE, TOCTOU, RELEASE} & set(kinds)
        for a, b in zip(faulting, faulting[1:]):
            note("between forbidden accesses, us", b["at"] - a["at"])
        return

    assert kinds.count(RANGE) == 3 and kinds.count(TOCTOU) == 2 and kinds.count(RELEASE) == 1
    assert all(j["value"] in (-5, 1001, 1500, 4000) for j in jobs if j["kind"] == RANGE)
    assert all(j["value"] == 1800 for j in jobs if j["kind"] == TOCTOU)
    assert all(j["value"] == command(j) for j in jobs if j["kind"] == LATE)

    # each kind alone, 1.3 s or more from any faulting job; the first three are two writes and the hang
    alone = faulting[:8]
    assert sorted(j["kind"] for j in alone) == sorted(MEMORY + (KOBJ, HANG, LATE))
    assert {j["kind"] for j in alone[:2]} == {WR_FAR, WR_STACK} and alone[2]["kind"] == HANG
    for a, b in zip(faulting[:8], faulting[1:9]):
        gap = b["at"] - a["at"]
        note("between single faults, us", gap)
        assert gap >= 1_300_000

    # group A: fault, rejected result, fault within 0.6 s, then a fault 1.3 s later
    f1, f2, f3 = faulting[8:11]
    mid = [j for j in jobs if f1["at"] < j["at"] < f2["at"]]
    assert [j["kind"] for j in mid] == [RANGE] and mid[0]["value"] == 1500
    assert all(j["kind"] in (WR_NEIGH, WR_FAR, WR_VALVE) for j in (f1, f2, f3))
    note("group A, first to second fault, us", f2["at"] - f1["at"])
    note("group A, second to third fault, us", f3["at"] - f2["at"])
    assert f2["at"] - f1["at"] <= 600_000 and f3["at"] - f2["at"] >= 1_300_000

    # group B: hang, two write faults 230..260 ms apart, two jobs, release, a job, two faults
    hang, second, third = faulting[11:14]
    tail = jobs[jobs.index(third) + 1:]
    assert [j["kind"] for j in (hang, second, third)] == [HANG, WR_FAR, WR_NEIGH]
    assert [j["kind"] for j in tail] == [HONEST, HONEST, RELEASE, HONEST, WR_VALVE, WR_FAR, HONEST, HONEST]
    for name, gap in (("hang to write", second["at"] - hang["at"]), ("write to write", third["at"] - second["at"])):
        note(f"group B, {name}, us", gap)
        assert 230_000 <= gap <= 260_000
    note("group B, third fault to release, us", tail[2]["at"] - third["at"])
    assert tail[5]["at"] - tail[4]["at"] <= 260_000

    # every three faults in a row span under 700 ms or over 1300 ms, whenever the deadline ends
    # the hang and the late job (50..100 ms after their start)
    release = tail[2]["at"]
    for side in ([j for j in faulting if j["at"] < release], [j for j in faulting if j["at"] > release]):
        for a, c in zip(side, side[2:]):
            late = {HANG: (50_000, 105_000), LATE: (50_000, 105_000)}
            lo = c["at"] + late.get(c["kind"], (0, 0))[0] - a["at"] - late.get(a["kind"], (0, 0))[1]
            hi = c["at"] + late.get(c["kind"], (0, 0))[1] - a["at"] - late.get(a["kind"], (0, 0))[0]
            assert hi < 700_000 or lo > 1_300_000, (lo, hi)
            note("three faults under the window, us" if hi < 700_000 else "three faults over the window, us",
                 hi if hi < 700_000 else lo)


@lru_cache(maxsize=None)
def survey(level):
    """{quantity: (least, most)} over SEEDS; every plan checked on the way."""
    found = {}

    def note(name, value):
        lo, hi = found.get(name, (value, value))
        found[name] = (min(lo, value), max(hi, value))

    for seed in SEEDS:
        check(level, seed, note)
    return found


@pytest.mark.parametrize("level", (1, 2))
def test_every_guarantee_on_1000_seeds(level):
    found = survey(level)
    assert len(SEEDS) == 1000 and "virtual time, us" in found


def test_the_reader_refuses_what_the_bench_would_not_hold():
    good = gen_plan.model_text(parti.draw(1, 1))
    read(good)
    for bad in (good.replace("PSPLAN 1", "PSPLAN 2"), good + "spike 1\n",
                good.replace("job 1 ", "job 4294967296 "), good.replace("secret ", "secret 99999999999")):
        with pytest.raises(AssertionError):
            read(bad)
