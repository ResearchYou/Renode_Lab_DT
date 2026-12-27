"""Host suite of the level 1 pure functions (R3..R7 and the SPEC section 7 worked examples).

No case fixes the debounce method or when in CROSS green the pedestrian phase starts, apart
from the worked example of the specification. Inputs are drawn per run.

cases(rng) gives labkit.hostjudge Cases. build() and run_local() run them without the sandbox
(which needs root): for this machine's tests and for the reference.
"""
from __future__ import annotations

import os
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "trusted/model"),
                os.environ.get("LABKIT_DIR", str(Path.home() / "Renode_Lab_DT-factory/factory/kit"))]
import corridor  # noqa: E402
from labkit.hostjudge import Case  # noqa: E402

SOURCES = ("src/seq.c", "src/frame.c", "src/plan.c")
PHASES = ["G_MAIN", "Y_MAIN", "AR_MAIN", "G_CROSS", "Y_CROSS", "AR_CROSS"]   # enum values 0..5
PH_FLASH_START, PH_ALLRED_START, PH_FAIL_FLASH = 6, 7, 8
NONE, WALK, CLEAR = 0, 1, 2


def cases(rng: random.Random) -> list[Case]:
    out: list[Case] = []

    def add(name, call, args, expect):
        out.append(Case(name, call, tuple(args), expect))

    # ---- clearance (R6)
    for i, w in enumerate([6000, 9000, 13000] + [rng.randint(6000, 13000) for _ in range(8)]):
        add(f"clearance_{i}", "clearance", [w], (w + 11) // 12)

    # ---- CRC and frames
    add("crc_vector", "crc", [b"123456789"], 0x29B1)
    add("crc_empty", "crc", [b""], 0xFFFF)
    for i in range(4):
        data = bytes(rng.randrange(256) for _ in range(rng.randint(1, 30)))
        add(f"crc_{i}", "crc", [data], corridor.crc16_ccitt_false(data))
    add("parse_sync", "parse", [bytes.fromhex("0f01040001e240bea5")], (0, 0x0F, 1, 4, 0, 1, 0xE2, 0x40))
    add("parse_preempt", "parse", [bytes.fromhex("12030101084f")], (0, 0x12, 3, 1, 1))
    add("parse_bad_crc", "parse", [bytes.fromhex("0f05010088b5")], -1)
    payload = bytes(rng.randrange(256) for _ in range(16))
    full = corridor.build_frame(0x10, 2, payload)
    add("parse_longest", "parse", [full], (0, 0x10, 2, 16, *payload))
    add("parse_short", "parse", [full[:4]], -1)
    add("parse_truncated", "parse", [full[:-1]], -1)
    add("parse_extra_byte", "parse", [full + b"\0"], -1)
    add("parse_length_17", "parse", [_with_crc(bytes([0x0F, 1, 17]) + bytes(17))], -1)

    plan = {"cycle": rng.randint(6000, 10000), "main": rng.randint(1500, 3000),
            "offsets": [rng.randrange(6000) for _ in range(4)]}
    cross = plan["cycle"] - plan["main"] - 800
    add("plan_decode", "decode", [2, corridor.encode_plan(plan)],
        (0, plan["cycle"], plan["main"], cross, *plan["offsets"]))
    add("plan_decode_type", "decode", [1, corridor.encode_plan(plan)], -1)
    add("plan_decode_short", "decode", [2, corridor.encode_plan(plan)[:-1]], -1)
    add("plan_decode_main_too_long", "decode",
        [2, corridor.encode_plan({**plan, "main": plan["cycle"]})], -1)

    # ---- plan arithmetic
    add("offset_worked", "offset", [1854, 6000], 1852)
    add("offset_zero", "offset", [0, 6000], 0)
    add("phase_worked", "phase", [12345, 1200, 6000], 5145)
    add("slew_worked", "slew", [2], -400)
    add("slew_cap_high", "slew", [-50], 600)
    add("slew_cap_low", "slew", [50], -600)
    for i in range(6):
        cyc = rng.randint(6000, 10000)
        travel, corr, off = rng.randint(1, 30000), rng.randrange(1, 10**6), rng.randrange(cyc)
        add(f"offset_{i}", "offset", [travel, cyc], corridor.offset_for_travel(travel, cyc))
        add(f"phase_{i}", "phase", [corr, off, cyc], corridor.corridor_phase(corr, off, cyc))
        err = rng.randint(-5, 5)
        add(f"slew_{i}", "slew", [err], corridor.slew_ppm(err))

    # ---- the sequencer (R3, R4, R5, R6)
    def step(name, ph, elapsed, pending, expect, main=3000, cross=4000):
        add(name, "step", [PHASES.index(ph), elapsed, pending, main, cross], expect)

    def stay(name, ph, elapsed, pending=0, **kw):
        step(name, ph, elapsed, pending, (0, -1, 0), **kw)

    stay("worked_g_main_2999", "G_MAIN", 2999, 1)
    step("worked_g_main_3000", "G_MAIN", 3000, 1, (1, PHASES.index("Y_MAIN"), 0))
    step("worked_ar_main", "AR_MAIN", 100, 1, (1, PHASES.index("G_CROSS"), 1))
    main, cr = rng.randint(1500, 3000), rng.randint(3000, 6000)
    stay("min_green_main", "G_MAIN", corridor.MIN_GREEN_MS - 1, main=main, cross=cr)
    stay("min_green_cross", "G_CROSS", corridor.MIN_GREEN_MS - 1, main=main, cross=cr)
    stay("split_main_before", "G_MAIN", main - 1, main=main, cross=cr)
    step("split_main_after", "G_MAIN", main, 0, (1, 1, 0), main=main, cross=cr)
    stay("split_cross_before", "G_CROSS", cr - 1, main=main, cross=cr)
    step("split_cross_after", "G_CROSS", cr, 0, (1, 4, 0), main=main, cross=cr)
    for ph, nxt, want, tol in (("Y_MAIN", 2, 300, 15), ("Y_CROSS", 5, 300, 15),
                               ("AR_MAIN", 3, 100, 10), ("AR_CROSS", 0, 100, 10)):
        stay(f"{ph.lower()}_not_short", ph, want - tol - 1)
        step(f"{ph.lower()}_not_long", ph, want + tol + 1, 0, (1, nxt, 0))
    step("no_request_no_walk", "AR_MAIN", 120, 0, (1, 3, 0))

    # ---- aspects (R2, R7): one aspect per group, no conflict
    red = corridor.ALL_RED
    for ph, name in ((0, "g_main"), (1, "y_main"), (2, "ar_main"), (4, "y_cross"), (5, "ar_cross")):
        add(f"aspects_{name}", "aspects", [ph, NONE, 0],
            corridor.seq_aspects(PHASES[ph], 0, 0, False))
    add("aspects_g_cross", "aspects", [3, NONE, 0], corridor.seq_aspects("G_CROSS", 0, 0, False))
    add("aspects_walk", "aspects", [3, WALK, 0], corridor.seq_aspects("G_CROSS", 0, 1, False))
    add("aspects_clear_on", "aspects", [3, CLEAR, 1], corridor.seq_aspects("G_CROSS", 0, 2, True))
    add("aspects_clear_off", "aspects", [3, CLEAR, 0], corridor.seq_aspects("G_CROSS", 0, 2, False))
    add("aspects_allred_start", "aspects", [PH_ALLRED_START, NONE, 0], red)
    for ph, name in ((PH_FLASH_START, "startup"), (PH_FAIL_FLASH, "fail")):
        add(f"aspects_{name}_flash_on", "aspects", [ph, NONE, 1], corridor.ALL_YELLOW)
        add(f"aspects_{name}_flash_off", "aspects", [ph, NONE, 0], 0)
    return out


def _with_crc(body: bytes) -> bytes:
    return body + corridor.crc16_ccitt_false(body).to_bytes(2, "big")


def build(app: Path, out: Path) -> Path:
    """cc of the trusted driver with the three pure sources of the tree `app`."""
    native = Path(sys.modules[Case.__module__].__file__).with_name("native")
    exe = Path(out) / "producer"
    subprocess.run(["cc", "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", f"-I{native}",
                    f"-I{Path(app) / 'include'}", str(Path(__file__).with_name("driver.c")),
                    *(str(Path(app) / s) for s in SOURCES), "-o", str(exe)], check=True)
    return exe


def run_local(exe: Path, todo: list[Case]) -> dict[str, bool]:
    """{case id: right}. One process per case; no sandbox, so only for trusted sources."""
    result = {}
    for case in todo:
        args = " ".join("x" + a.hex() if isinstance(a, bytes) else str(a) for a in case.args)
        read, write = os.pipe()
        try:
            subprocess.run([str(exe)], input=f"CALL 1 {case.call} {args}\n".encode(), timeout=5,
                           pass_fds=[write], env={"LABKIT_REPLY_FD": str(write)},
                           stdout=subprocess.DEVNULL, check=False)
            os.close(write)
            write = -1
            words = os.read(read, 1 << 16).split()
        finally:
            os.close(read)
            if write >= 0:
                os.close(write)
        want = case.expect if isinstance(case.expect, tuple) else (case.expect,)
        result[case.id] = words == [b"RET", b"1", *(str(v).encode() for v in want)]
    return result


if __name__ == "__main__":
    import tempfile

    app = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "reference/firmware-l1"
    with tempfile.TemporaryDirectory() as tmp:
        got = run_local(build(app, Path(tmp)), cases(random.Random()))
    bad = sorted(k for k, ok in got.items() if not ok)
    print(f"host suite: {len(got)} cases, {len(got) - len(bad)} passed, failed: {', '.join(bad) or 'none'}")
    raise SystemExit(bool(bad))
