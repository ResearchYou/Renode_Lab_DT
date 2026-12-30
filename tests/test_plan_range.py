"""1000 seeds a level from base 1 and 50001: every drawn field is in the SPEC/reader range and
gen_plan.py's text parses back to the same plan (unknown field rejected as ReaderPeer.cs does)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_plan  # noqa: E402

link = gen_plan.link

READER_KINDS = ("connect", "disconnect", "read", "probe", "dup", "noise", "flood")  # ReaderPeer.cs:244-300
DRAW_KINDS = ("connect", "disconnect", "read", "probe", "dup", "noise")             # SPEC.md:78
NOISE_KINDS = ("badfcs", "foreign", "cut")                                         # SPEC.md:93
FAULT_NAMES = ("lose_i", "lose_ack", "rnr", "rnr_us", "mute")                      # ReaderPeer.cs:206
STEP_FIELDS = ("gap", "limit", "window", "maxi", "reg", "n", "serial", "split", "cut",
               "quiet", "count", "fgap", "what")
INT_FIELDS = {"gap", "limit", "window", "maxi", "reg", "n", "serial", "split", "cut",
              "quiet", "count", "fgap"}


class BadPlan(ValueError):
    pass


def parse_text(text):
    """ReaderPeer.cs Load (171-218): rejects an unknown field or line as the reader does."""
    rows = text.splitlines()
    if not rows or rows[0] != "MLPLAN 1":
        raise BadPlan("not a MeterLink plan")
    plan = {"steps": [], "values": {}}
    for line in rows[1:]:
        w = line.split(" ")
        if w[0] == "":
            continue
        if w[0] in ("level", "seed", "addr", "other", "ack", "phase", "end"):
            if len(w) != 2:
                raise BadPlan("bad line: " + line)
            plan[w[0]] = int(w[1])
        elif w[0] == "step":
            s = {"kind": w[2], "index": int(w[1]), "faults": {}}
            for kv in w[3:]:
                p = kv.split("=")
                if len(p) != 2:
                    raise BadPlan("bad field: " + line)
                if p[0] == "what":
                    s["what"] = p[1]
                    continue
                if p[0] not in INT_FIELDS and p[0] not in FAULT_NAMES:
                    raise BadPlan("unknown field: " + line)
                x = int(p[1])
                if p[0] == "quiet":
                    s["quiet"] = x != 0
                elif p[0] in FAULT_NAMES:
                    s["faults"][p[0]] = x
                else:
                    s[p[0]] = x
            plan["steps"].append(s)
        elif w[0] == "value":
            if len(w) != 5:
                raise BadPlan("bad value line: " + line)
            reg, serial, n = int(w[1]), int(w[2]), int(w[3])
            hx = w[4]
            if len(hx) % 2 or any(c not in "0123456789abcdefABCDEF" for c in hx):
                raise BadPlan("bad hex: " + line)
            plan["values"][(reg, serial, n)] = bytes.fromhex(hx)
        else:
            raise BadPlan("unknown plan line: " + line)
    return plan


def check_values(plan, values, level, seed):
    """Register table: 16-bit register, length at most 900 inside the 1024-byte window."""
    for (reg, serial, n), v in values.items():
        assert 0 <= reg <= 0xFFFF, f"level={level} seed={seed} value reg {reg}"
        assert serial >= 0, f"level={level} seed={seed} value serial {serial}"
        assert 0 <= n <= 900, f"level={level} seed={seed} value n {n}"          # SPEC.md:363
        assert n <= 1024, f"level={level} seed={seed} value n {n} > window 1024"  # ReaderPeer.cs:105
        assert len(v) == n, f"level={level} seed={seed} value ({reg},{serial},{n}) len {len(v)}"
        assert v == link.value(seed, reg, serial, n), \
            f"level={level} seed={seed} value ({reg},{serial},{n}) differs from link.value"
    for s in plan["steps"]:
        if s["kind"] == "read":
            assert (s["reg"], s["serial"], s["n"]) in values, f"level={level} seed={seed} read value missing"
        if "reg" in s:
            assert (s["reg"], 0, 4) in values, f"level={level} seed={seed} default value missing"


def check_step(s, level, seed):
    kind = s["kind"]
    where = f"level={level} seed={seed} step {s.get('kind')}"
    assert kind in READER_KINDS, f"unknown kind {kind} ({where})"
    assert kind in DRAW_KINDS, f"drawn kind {kind} ({where})"
    assert isinstance(s["gap"], int) and s["gap"] > 0, f"gap {s['gap']} ({where})"
    assert isinstance(s["limit"], int) and s["limit"] > 0, f"limit {s['limit']} ({where})"
    quiet = s.get("quiet", False)
    if quiet:
        assert kind == "read", f"quiet on {kind} ({where})"
        assert (1_000_000 <= s["gap"] <= 1_400_000
                or 3_100_000 <= s["gap"] <= 3_500_000), f"quiet gap {s['gap']} ({where})"  # SPEC.md:196
    else:
        assert 100_000 <= s["gap"] <= 200_000, f"gap {s['gap']} ({where})"  # SPEC.md:183
    if kind == "connect":
        assert 1 <= s["window"] <= 4, f"window {s['window']} ({where})"  # SPEC.md:122,187-188
        hi = 64 if level == 1 else 48
        assert 32 <= s["maxi"] <= hi, f"maxi {s['maxi']} ({where})"  # SPEC.md:182
        assert s["maxi"] <= 64, f"maxi {s['maxi']} > ML_INFO_MAX ({where})"  # SPEC.md:363
    if "reg" in s:
        assert 0 <= s["reg"] <= 0xFFFF, f"reg {s['reg']} ({where})"  # ReaderPeer.cs:257,278 (16 bit)
    if kind == "noise":
        assert s["what"] in NOISE_KINDS, f"what {s['what']} ({where})"
        assert 2 <= s["cut"] <= 6, f"cut {s['cut']} ({where})"  # SPEC.md:215
    if kind == "read":
        n = s["n"]
        assert (4 <= n <= 8) or (200 <= n <= 900), f"n {n} ({where})"  # SPEC.md:181,363
        assert 1 <= n <= 900 and n <= 1024, f"n {n} ({where})"
        assert s["serial"] >= 1, f"serial {s['serial']} ({where})"
        assert 0 <= s["split"] <= 3, f"split {s['split']} ({where})"  # msg length is 4
        assert isinstance(s.get("quiet"), bool), f"quiet missing ({where})"
        for name, val in s.get("faults", {}).items():
            assert name in FAULT_NAMES, f"fault {name} ({where})"
            if name == "lose_i":
                assert val >= 0, f"lose_i {val} ({where})"  # SPEC.md:86
            elif name == "lose_ack":
                assert val >= 0, f"lose_ack {val} ({where})"  # SPEC.md:87
            elif name == "rnr":
                assert val >= 1, f"rnr {val} ({where})"  # SPEC.md:88
            elif name == "rnr_us":
                assert 500_000 <= val <= 900_000, f"rnr_us {val} ({where})"  # SPEC.md:194
            elif name == "mute":
                assert val >= 1, f"mute {val} ({where})"


def check_plan(plan, values, level, seed):
    where = f"level={level} seed={seed}"
    assert plan["level"] == level, where
    assert plan["seed"] == seed, where
    assert 0x10 <= plan["addr"] <= 0x6F, f"addr {plan['addr']} ({where})"  # SPEC.md:179
    assert 0x10 <= plan["other"] <= 0x6F, f"other {plan['other']} ({where})"  # SPEC.md:179
    assert plan["other"] != plan["addr"], f"other == addr ({where})"
    assert 40_000 <= plan["ack"] < 60_000, f"ack {plan['ack']} ({where})"  # SPEC.md:182
    assert plan["ack"] % 100 == 0, f"ack step {plan['ack']} ({where})"
    assert 0 <= plan["phase"] < link.TICK, f"phase {plan['phase']} ({where})"  # link.py:41,176
    assert plan["end"] > 0 and plan["end"] % link.STAMP == 0, f"end {plan['end']} ({where})"
    top = 14_500_000 if level == 1 else 37_000_000
    assert plan["steps"], f"no steps ({where})"
    for s in plan["steps"]:
        check_step(s, level, seed)
    # SPEC.md:82: the plan's end is the sum of all gaps and limits (first step starts at 200 ms);
    # SPEC.md:185 gives the planned end range; link.py:255 adds up to three 100 ms stamps.
    scheduled = 200_000 + sum(s["gap"] + s["limit"] for s in plan["steps"])
    assert scheduled <= top, f"scheduled end {scheduled} > SPEC planned end {top} ({where})"
    assert plan["end"] == (scheduled // link.STAMP + 3) * link.STAMP, f"end {plan['end']} ({where})"
    assert plan["end"] <= top + 3 * link.STAMP, f"end {plan['end']} ({where})"
    check_values(plan, values, level, seed)


def test_plans_in_range_and_text_roundtrip():
    for level in (1, 2):
        for base in (1, 50001):
            for seed in range(base, base + 1000):
                drawn = link.draw(level, seed)
                text = gen_plan.model_text(drawn)
                got = parse_text(text)
                values = got.pop("values")
                for key in ("level", "seed", "addr", "other", "ack", "phase", "end"):
                    assert got[key] == drawn[key], f"level={level} seed={seed} {key} roundtrip"
                assert len(got["steps"]) == len(drawn["steps"]), f"level={level} seed={seed} step count"
                for i, (want, have) in enumerate(zip(drawn["steps"], got["steps"])):
                    assert have.pop("index") == i, f"level={level} seed={seed} step index"
                    w = dict(want)
                    if not w.get("faults"):
                        w.pop("faults", None)
                    h = dict(have)
                    if not h.get("faults"):
                        h.pop("faults", None)
                    assert h == w, f"level={level} seed={seed} step roundtrip {w} != {h}"
                check_plan(drawn, values, level, seed)
                check_plan(got, values, level, seed)


def test_parser_rejects_unknown_field_and_line():
    plan = link.draw(1, 1)
    text = gen_plan.model_text(plan)
    bad = text.replace("gap=", "bogus=1 gap=", 1)
    try:
        parse_text(bad)
    except BadPlan as e:
        assert "unknown field" in str(e)
    else:
        raise AssertionError("unknown field accepted")
    try:
        parse_text("MLPLAN 1\nnonsense 3\n")
    except BadPlan as e:
        assert "unknown plan line" in str(e)
    else:
        raise AssertionError("unknown line accepted")

# ---- lk13: level 1 gets R14/R15 in its plan (D2), level 2's draw stays equal (D3) ----
import hashlib  # noqa: E402
import json  # noqa: E402

OLD_L1_KINDS = ("connect", "read", "read", "noise", "read", "noise", "read", "noise", "read",
                "read", "disconnect", "probe", "connect", "read", "read", "disconnect")
L2_DRAW_SHA256 = "f0a01948451e29458832d471a082fb37010331b981e4d521486ff335c32d7bf3"


def is_subsequence(needle, haystack):
    it = iter(haystack)
    return all(any(x == y for y in it) for x in needle)


def test_l1_plan_keeps_old_steps_and_adds_the_timed_rules():
    for base in (1, 50001):
        for seed in range(base, base + 1000):
            plan = link.draw(1, seed)
            steps = plan["steps"]
            kinds = [s["kind"] for s in steps]
            assert is_subsequence(OLD_L1_KINDS, kinds), (seed, kinds)
            assert kinds.count("connect") == 3 and kinds.count("disconnect") == 2
            assert kinds.count("probe") == 2
            dups = [i for i, s in enumerate(steps) if s["kind"] == "dup"]
            assert len(dups) == 1, seed
            prev = steps[dups[0] - 1]
            assert prev["kind"] == "read" and not prev.get("split") and prev["n"] <= 16, seed
            shorts = [i for i, s in enumerate(steps)
                      if s["kind"] == "read" and s.get("quiet")]
            assert len(shorts) == 1, seed
            short = steps[shorts[0]]
            assert link.SHORT_QUIET[0] <= short["gap"] <= link.SHORT_QUIET[1], seed
            assert not short.get("faults"), seed
            longs = [i for i, s in enumerate(steps)
                     if s["kind"] == "read" and "mute" in s.get("faults", {})]
            assert len(longs) == 1, seed
            long = steps[longs[0]]
            assert link.LONG_QUIET[0] <= long["limit"] <= link.LONG_QUIET[1], seed
            assert not long.get("quiet"), seed
            assert steps[longs[0] + 1]["kind"] == "probe", seed
            assert steps[longs[0] + 2]["kind"] == "connect", seed
            assert shorts[0] > longs[0] + 2, seed          # (b) after the new connect
            for s in steps:
                bad = set(s.get("faults", {})) - {"mute"}
                assert not bad, (seed, s["kind"], bad)     # no lost answer needs a resend


def test_l1_reference_passes_without_a_resend_timer(monkeypatch):
    monkeypatch.setattr(link, "T1", 10**9)
    for base in (1, 50001):
        for seed in range(base, base + 25):
            plan = link.draw(1, seed)
            result, _, verdict = link.evaluate(link.fly(plan, "reference"), plan)
            assert verdict == "pass", (seed, {c: w for c, w in result.items() if w})


def test_level2_draw_is_equal_to_d1ba8d47():
    blob = "\n".join(json.dumps(link.draw(2, seed), sort_keys=True)
                     for seed in range(1, 1001)).encode("ascii")
    assert hashlib.sha256(blob).hexdigest() == L2_DRAW_SHA256
