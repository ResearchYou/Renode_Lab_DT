"""D3: the deferred-answer draw guarantees hold in 1000 generated level 2 plan texts."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/tools"), str(ROOT / "trusted/model")]
import gen_plan  # noqa: E402

meter = gen_plan.meter
BYTE_US = meter.BYTE_US
REQ_LEN = meter.REQ_LEN


def plan_of(seed: int):
    text = gen_plan.drawn(seed, 2)
    assert text.startswith("METERPLAN 1\n") and text.endswith("\nEND\n")
    reqs, bwins = [], []
    for row in text.splitlines()[1:-1]:
        w = row.split(" ")
        if w[0] == "req":
            t = float(w[2])
            frame = bytes(int(b, 16) for b in w[3:])
            reqs.append((t, frame, meter.parse_request(frame)))
        elif w[0] == "bwin":
            bwins.append((float(w[2]), float(w[3]), int(w[4])))
    return reqs, bwins


def test_the_deferred_guarantees_in_1000_generated_plan_texts():
    counts = dict(two_defer=0, phase250=0, no_overlap=0, windows_overlap=0,
                  both_pending_at_quiet=0, windows_end_before_burst=0)
    for seed in range(1, 1001):
        reqs, bwins = plan_of(seed)
        defs = [(t, rq) for t, f, rq in reqs if f[1] == meter.CMD_DEFER and rq is not None]
        assert len(defs) == 2, seed
        counts["two_defer"] += 1
        (t1, r1), (t2, r2) = defs
        t1, t2 = min(t1, t2), max(t1, t2)
        r1, r2 = (r1, r2) if defs[0][0] == t1 else (r2, r1)

        if all(int(t) % 500 == 250 for t, _ in defs):
            counts["phase250"] += 1

        ok = True
        for idx, (td, _) in enumerate(defs):
            start, end = td - (REQ_LEN - 1) * BYTE_US, td
            for j, (t, f, _) in enumerate(reqs):
                if f[1] == meter.CMD_DEFER and t == td:
                    continue
                os_, oe = t - (REQ_LEN - 1) * BYTE_US, t
                if not (oe <= start or os_ >= end):
                    ok = False
        counts["no_overlap"] += int(ok)

        d1, d2 = r1[1] * 1000, r2[1] * 1000
        if t2 < t1 + d1:
            counts["windows_overlap"] += 1
        end1, end2 = t1 + d1, t2 + d2
        quiet = [(t, f, rq) for t, f, rq in reqs
                 if t2 < t < min(end1, end2) and rq is not None and rq[0] == meter.CMD_READ]
        others = [t for t, f, rq in reqs if t2 < t < min(end1, end2)]
        if len(quiet) == 1 and len(others) == 1:
            counts["both_pending_at_quiet"] += 1

        bursts = [a for a, _, _ in bwins if a > t1]
        if bursts and max(end1, end2) + meter.DEFER_WINDOW_US < bursts[0]:
            counts["windows_end_before_burst"] += 1
    assert counts == dict(two_defer=1000, phase250=1000, no_overlap=1000,
                          windows_overlap=1000, both_pending_at_quiet=1000,
                          windows_end_before_burst=1000), counts
