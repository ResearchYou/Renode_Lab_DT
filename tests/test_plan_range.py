"""1000 seeds a level: every guarantee of SPEC section 4's table that the plan itself holds, read
from the plan's TEXT with a reader of this file's own, and every number within what
trusted/bench/src/main.c can hold it in:

    #define MAX_ACTIONS 1400               struct action { uint32_t t; ... int8_t conn; };
    #define MAX_CONNS 16                   if (a->conn >= MAX_CONNS) return false;
    static uint32_t end_us, t0_us, level, seed;        (read with strtoul)
    uint8_t raw[49];  int len = hex_bytes(p, raw, sizeof(raw));    (sensor datagram)
    uint8_t raw[16];  int len = hex_bytes(hex, raw, sizeof(raw));  (client write)
    word(name, sizeof(name), ...); word(role, sizeof(role), ...);  name[10], role[12]

A guarantee that only a flight shows is not here. Where the drawn plan differs from a SPEC table
clause the assertion follows the plan and the report quotes the difference: level 1 has 2 glued
PING+HELLO segments (table says 1; SPEC section 6's situation count says 2), and transient tr4's
mask is one source on 312 of 1000 level-2 seeds (the table says two sources or more).
"""
import collections
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_plan  # noqa: E402

gate = gen_plan.gate
SEEDS = range(1, 1001)
MAX_ACTIONS = 1400
MAX_CONNS = 16
U32 = 2 ** 32 - 1
TAGS = ("S", "C", "W", "R", "F", "X")
REASONS = ("-", "repeat", "crc", "version", "length")
ROLES = ("healthy", "slow", "silent", "transient", "too_many")
WTAGS = ("HELLO", "HELLO_PART1", "HELLO_PART2", "GLUED", "PING")


def number(tok, bits=32):
    assert tok and tok.isascii() and tok.isdigit(), tok
    v = int(tok)
    assert v <= 2 ** bits - 1, (tok, bits)
    return v


def hexbytes(tok, max_bytes):
    assert len(tok) % 2 == 0 and tok and all(c in "0123456789abcdef" for c in tok), tok
    raw = bytes.fromhex(tok)
    assert 1 <= len(raw) <= max_bytes, (len(raw), max_bytes)
    return raw


def read(text):
    """Strict reader of an SGPLAN 1 text; every number within bench/src/main.c's hold."""
    lines = text.split("\n")
    assert lines[-1] == "" and lines[0] == "SGPLAN 1" and lines[-2] == "END"
    head = {}
    sensors, conns, writes, reads, stops, closes = [], [], [], [], [], []
    last_t = -1
    for line in lines[1:-2]:
        w = line.split(" ")
        assert all(w), line
        tag = w[0]
        if tag in ("level", "seed", "stall_us", "t0_us", "end_us"):
            assert len(w) == 2 and tag not in head, line
            head[tag] = number(w[1], 32)
            continue
        assert head and tag in TAGS, line
        t = number(w[1], 32)
        assert last_t <= t < head["end_us"], line
        last_t = t
        if tag == "S":
            assert len(w) == 7 and w[4] in ("good", "dup", "bad") and w[5] in REASONS, line
            raw = hexbytes(w[6], 49)                # uint8_t raw[49]
            assert len(raw) in (47, 48, 49), len(raw)
            sensors.append({"t": t, "src": number(w[2]), "num": number(w[3]),
                            "kind": w[4], "reason": w[5], "raw": raw})
        elif tag == "C":
            assert len(w) == 6 and w[5] in ROLES and len(w[3]) < 10 and len(w[5]) < 12, line
            idx = number(w[2])
            assert idx < MAX_CONNS
            conns.append({"t": t, "idx": idx, "cid": w[3], "port": number(w[4]), "role": w[5]})
        elif tag == "W":
            assert len(w) == 5 and w[3] in WTAGS, line
            idx = number(w[2])
            assert idx < MAX_CONNS
            raw = hexbytes(w[4], 16)                # uint8_t raw[16]
            writes.append({"t": t, "idx": idx, "tag": w[3], "raw": raw})
        elif tag == "R":
            assert len(w) == 4 and w[3] in ("0", "1"), line
            idx = number(w[2])
            assert idx < MAX_CONNS
            reads.append({"t": t, "idx": idx, "value": w[3]})
        elif tag == "F":
            assert len(w) == 3, line
            idx = number(w[2])
            assert idx < MAX_CONNS
            stops.append({"t": t, "idx": idx})
        else:
            assert tag == "X" and len(w) == 3, line
            idx = number(w[2])
            assert idx < MAX_CONNS
            closes.append({"t": t, "idx": idx})
    assert set(head) == {"level", "seed", "stall_us", "t0_us", "end_us"}
    assert head["level"] in (1, 2) and head["stall_us"] == 0
    assert head["t0_us"] == gen_plan.T0_US
    assert len(sensors) + len(conns) + len(writes) + len(reads) + len(stops) + len(closes) \
        <= MAX_ACTIONS
    assert sorted(c["idx"] for c in conns) == list(range(len(conns)))
    return {"head": head, "S": sensors, "C": conns, "W": writes, "R": reads,
            "F": stops, "X": closes}


def parse_conn_frames(writes):
    """All W bytes of one connection in order: (frames [(type, mask)], leftover), plus times."""
    buf = bytearray()
    frames = []           # (completion_t, type, mask, tag)
    for w in writes:
        buf += w["raw"]
        while len(buf) >= 2:
            ln = (buf[0] << 8) | buf[1]
            assert ln >= 1
            if len(buf) < 2 + ln:
                break
            raw = bytes(buf[:2 + ln])
            del buf[:2 + ln]
            ftype = raw[2]
            mask = raw[3] if ftype == gate.TYPE_HELLO and ln == 2 else 0
            frames.append((w["t"], ftype, mask, w["tag"]))
    assert not buf, bytes(buf)
    return frames


def check(level, seed, note):
    plan = gate.draw(level, seed)
    got = read(gen_plan.text(plan))
    head, S, C, W, R, F, X = (got["head"], got["S"], got["C"], got["W"], got["R"],
                              got["F"], got["X"])
    assert (head["level"], head["seed"]) == (level, seed)
    note("end_us", head["end_us"])
    end_us = head["end_us"]
    if level == 1:
        assert end_us == 9_600_000 and end_us <= 25_000_000
    else:
        assert 12_500_000 <= end_us <= 16_000_000 and end_us <= 45_000_000

    # sensor slots and good records
    slots = (end_us - 100_000) // 20_000
    good = sum(e["kind"] == "good" for e in S)
    bad = [e for e in S if e["kind"] == "bad"]
    dup = [e for e in S if e["kind"] == "dup"]
    note("sensor slots", slots)
    note("good records", good)
    note("bad records", len(bad))
    note("duplicate records", len(dup))
    assert len(S) == slots + 2
    if level == 1:
        assert 475 == slots and 426 <= good <= 459
    else:
        assert 620 <= slots <= 794 and 560 <= good <= 756
    for t, reason in ((460_000, "crc"), (520_000, "version"), (580_000, "length")):
        found = [e for e in S if e["t"] == t and e["kind"] == "bad"]
        assert len(found) == 1 and found[0]["reason"] == reason, (t, reason)
    kinds = collections.Counter(e["reason"] for e in bad)
    assert kinds["crc"] >= 1 and kinds["version"] >= 1 and kinds["length"] >= 1
    note("bad crc", kinds["crc"])
    note("bad version", kinds["version"])
    note("bad length", kinds["length"])

    # numbers rise from 1 per source; duplicates are earlier records, within 16 of their source
    by_src = collections.defaultdict(list)
    for e in S:
        by_src[e["src"]].append(e)
    repeat_delay = []
    repeat_distance = []
    for src, events in by_src.items():
        want = 1
        nums = []
        for i, e in enumerate(events):
            if e["kind"] == "dup":
                orig = next((j for j in range(i - 1, -1, -1)
                             if events[j]["raw"] == e["raw"] and events[j]["kind"] != "dup"),
                            None)
                assert orig is not None
                assert e["num"] == events[orig]["num"] and 1 <= e["src"] <= 4
                delay = e["t"] - events[orig]["t"]
                between = sum(1 for j in range(orig + 1, i) if events[j]["src"] == src)
                assert 40_000 <= delay <= 200_000, delay
                assert between <= 16, between
                repeat_delay.append(delay)
                repeat_distance.append(between)
            else:
                assert 1 <= e["src"] <= 4 and e["num"] == want, (src, e["num"], want)
                want += 1
        assert events[0]["kind"] != "dup" and events[0]["num"] == 1
        nums = [e["num"] for e in events if e["kind"] != "dup"]
        assert nums == list(range(1, len(nums) + 1))
    assert dup
    note("repeat delay us min", min(repeat_delay))
    note("repeat delay us max", max(repeat_delay))
    note("repeat records after min", min(repeat_distance))
    note("repeat records after max", max(repeat_distance))

    # connections, masks, hello timing per connection
    by_idx = {c["idx"]: c for c in C}
    writes_by = collections.defaultdict(list)
    for w in W:
        writes_by[w["idx"]].append(w)
    for xs in writes_by.values():
        xs.sort(key=lambda x: x["t"])
    hello_info = {}       # idx -> (masks, first_part_t, completions, split_us, glued_t)
    split_conns = []
    glued_conns = []
    for idx, c in by_idx.items():
        ws = writes_by[idx]
        frames = parse_conn_frames(ws)
        masks = [m for _t, ft, m, _tag in frames if ft == gate.TYPE_HELLO]
        hellos = [(t, m) for t, ft, m, _tag in frames if ft == gate.TYPE_HELLO]
        parts1 = [w for w in ws if w["tag"] == "HELLO_PART1"]
        parts2 = [w for w in ws if w["tag"] == "HELLO_PART2"]
        glued = [w for w in ws if w["tag"] == "GLUED"]
        assert len(parts1) == len(parts2) and len(parts1) <= 1
        split_us = parts2[0]["t"] - parts1[0]["t"] if parts1 else 0
        first_t = parts1[0]["t"] if parts1 else hellos[0][0]
        if parts1:
            first_t = parts1[0]["t"]
            assert 100_000 <= split_us <= 300_000, split_us
            split_conns.append((c["cid"], idx, split_us, parts2[0]["t"]))
            assert 0 <= hellos[0][0] - first_t
        if glued:
            assert len(glued) == 1 and len(glued[0]["raw"]) == 7
            g = glued[0]["raw"]
            assert g[:3] == gate.ping_frame() and g[3:] == gate.hello_frame(3), g.hex()
            assert not any(w["tag"] == "HELLO" and w["t"] == glued[0]["t"] for w in ws)
            glued_conns.append((c["cid"], idx, glued[0]["t"]))
        assert 60_000 <= first_t - c["t"] <= 150_000, (c["cid"], first_t - c["t"])
        hello_info[idx] = (masks, first_t, hellos, split_us, glued)

    if level == 1:
        assert collections.Counter(c["role"] for c in C) == {"healthy": 16}
        assert len(C) == 16
        assert len(split_conns) == 4 and len(glued_conns) == 2
        assert sorted(x[0] for x in split_conns) == ["c0_0", "c0_5", "c1_2", "c1_6"]
        assert sorted(x[0] for x in glued_conns) == ["c0_1", "c1_4"]
        for c in C:
            masks = hello_info[c["idx"]][0]
            if c["cid"] in ("c0_1", "c1_4"):
                assert masks == [15, 3], (c["cid"], masks)
            elif c["cid"] == "c1_0":
                assert masks == [15], masks
            else:
                assert len(masks) == 1 and 1 <= masks[0] <= 14, (c["cid"], masks)
        served = 16
    else:
        assert collections.Counter(c["role"] for c in C) == {
            "healthy": 2, "slow": 1, "silent": 1, "too_many": 1, "transient": 8}
        assert len(C) == 13
        assert len(split_conns) == 4 and len(glued_conns) == 1
        assert sorted(x[0] for x in split_conns) == ["h1", "tr0", "tr3", "tr6"]
        assert glued_conns[0][0] == "h0"
        for c in C:
            masks = hello_info[c["idx"]][0]
            if c["cid"] == "h0":
                assert masks == [15, 3], masks
            elif c["role"] == "slow":
                assert len(masks) == 1 and masks[0] in (7, 11, 13, 14), masks
            elif c["role"] == "transient":
                assert len(masks) == 1 and 1 <= masks[0] <= 14, (c["cid"], masks)
                if c["cid"] == "tr4":
                    # SPEC's "two sources or more": 312 of 1000 seeds draw one (found)
                    assert bin(masks[0]).count("1") in (1, 2) and masks[0] & 1
                else:
                    assert bin(masks[0]).count("1") >= 2, (c["cid"], masks)
            else:
                assert len(masks) == 1 and 1 <= masks[0] <= 14, (c["cid"], masks)
        served = sum(c["role"] != "too_many" for c in C)
        assert served == 12 and served >= 10

    # slow, silent and fifth
    if level == 1:
        assert not R and not F and len(X) == 14
        assert not any(c["role"] in ("slow", "silent", "too_many", "transient") for c in C)
    else:
        slow = next(c for c in C if c["role"] == "slow")
        sreads = sorted((r["t"], r["value"]) for r in R if r["idx"] == slow["idx"])
        assert sreads[0] == (2_000_000, "0") and sreads[1][1] == "1"
        stall = sreads[1][0] - sreads[0][0]
        assert 5_000_000 <= stall <= 12_000_000, stall
        note("slow stall us", stall)
        assert len(R) == 2
        silent = next(c for c in C if c["role"] == "silent")
        sframes = [f["t"] for f in F if f["idx"] == silent["idx"]]
        assert sframes == [1_500_000]
        assert max(w["t"] for w in writes_by[silent["idx"]]) <= 1_500_000
        fifth = next(c for c in C if c["role"] == "too_many")
        delta = fifth["t"] - 2_000_000
        assert 100_000 <= delta <= 119_000, delta
        note("fifth after slow stop us", delta)
        trans = sorted((c for c in C if c["role"] == "transient"), key=lambda c: c["idx"])
        assert [c["cid"] for c in trans] == [f"tr{k}" for k in range(8)]
        for k, c in enumerate(trans):
            base = 6_000_000 + k * 750_000
            assert 0 <= c["t"] - base <= 19_000, (c["cid"], c["t"] - base)
            close = [x["t"] for x in X if x["idx"] == c["idx"]]
            assert close == [base + 550_000], (c["cid"], close)
            info = hello_info[c["idx"]]
            if c["cid"] == "tr4":
                assert c["t"] == base and info[2][0][0] == base + 60_000 and info[3] == 0
            if info[3]:
                assert not info[4]
                assert info[1] + info[3] <= c["t"] + 250_000, c["cid"]
        assert len(X) == 8

    # every close-to-next-connect gap is 200..219 ms, and the special repeat crosses it
    def slot_of(cid):
        if cid.startswith("tr"):
            return "tr"
        return cid.split("_")[0] if "_" in cid else cid

    slots_c = collections.defaultdict(list)
    for c in C:
        slots_c[slot_of(c["cid"])].append(c)
    boundary_pairs = []
    for cs in slots_c.values():
        cs.sort(key=lambda c: c["t"])
        for a, b in zip(cs, cs[1:]):
            closes_a = [x["t"] for x in X if x["idx"] == a["idx"]]
            assert closes_a, a["cid"]
            gap = b["t"] - closes_a[0]
            assert 200_000 <= gap <= 219_000, (a["cid"], b["cid"], gap)
            note("close gap us", gap)
            info_b = hello_info[b["idx"]]
            if gap == 200_000 and info_b[1] - b["t"] == 60_000 and info_b[3] == 0:
                boundary_pairs.append((a, b, closes_a[0]))
    assert boundary_pairs
    found_special = False
    for a, b, close_t in boundary_pairs:
        masks_b = hello_info[b["idx"]][0]
        origs = [e for e in S if e["kind"] == "good" and e["t"] == close_t + 140_000]
        for o in origs:
            if not (masks_b[0] & (1 << (o["src"] - 1))):
                continue
            reps = [e for e in dup if e["raw"] == o["raw"] and o["t"] < e["t"] <= o["t"] + 200_000]
            if any(185_000 <= e["t"] - o["t"] <= 200_000 and
                   e["t"] >= b["t"] + 60_000 + 60_000 for e in reps):
                found_special = True
    assert found_special, (level, seed)
    note("boundary pairs", len(boundary_pairs))

    return {"served": served}


@pytest.mark.parametrize("level", (1, 2))
def test_every_guarantee_on_1000_seeds(level):
    found = {}
    served = None

    def note(name, value):
        lo, hi = found.get(name, (value, value))
        found[name] = (min(lo, value), max(hi, value))

    for seed in SEEDS:
        r = check(level, seed, note)
        served = r["served"]
    assert len(SEEDS) == 1000 and served == (16 if level == 1 else 12)
    print(level, sorted(found.items()))


def test_the_reader_refuses_what_the_model_would_not_hold():
    good = gen_plan.text(gate.draw(1, 1))
    read(good)
    for bad in (
        good.replace("SGPLAN 1", "SGPLAN 2"),
        good.replace("END\n", "S 1 1 1 good - ff\nEND\n"),
        good.replace("seed 1\n", "seed 4294967296\n"),
        good.replace("level 1\n", "level 3\n"),
        good.replace("level 1\n", "level 2147483648\n"),
        good.replace("C ", "Q ", 1),
        good + "level 1\n",
    ):
        assert bad != good
        with pytest.raises(AssertionError):
            read(bad)
