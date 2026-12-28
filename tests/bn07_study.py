#!/usr/bin/env python3
"""bn07 studies on the host model: Q1 guarantees, Q2 reference margins, Q3 wrong firmwares, Q4
accepted alternatives over 200 + 200 seeds, and Q6 the margins.json seeds again on the model.

    python -B tests/bn07_study.py [--seeds 200] [--out docs/bn07-study-rows.tsv]

Default seeds are 1..200 and 50001..50200.  One process; the whole study is about 3 minutes.
"""
import argparse
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/model")]
import bus  # noqa: E402

Q3 = ("slow_in_bus_thread", "slow_without_postponed", "deferred_never",
      "deferred_without_token", "stale_value", "one_deferred_slot",
      "deferred_reuses_first", "two_frames", "deferred_plus_report")
Q4 = ("single_reader", "reader_per_request", "postpones_all", "poller_1ms",
      "waits_10ms", "drop_25ms", "drop_90ms")
EXISTING = {"token", "poll-answer", "turn", "one-frame", "outbox"}
ALL_OLD = EXISTING | {"frame-check", "reply", "ignores", "frame-gap"}
MEASURE = {
    ("token", "first byte after a token, us"): ("token_use", "max"),
    ("poll-answer", "first byte after a token or poll, us"): ("use", "max"),
    ("reply", "reply or Reply Postponed, us"): ("reply", "max"),
    ("postponed", "reply or Reply Postponed, us"): ("reply", "max"),
    ("outbox", "tokens a report waited (counted)"): ("outbox_tokens", "max"),
    ("deferred", "tokens ready data waited (counted)"): ("deferred_tokens", "max"),
    ("retry", "token sent again, least us"): ("retry", "min"),
    ("retry", "token sent again, most us"): ("retry", "max"),
    ("search", "search poll, least us"): ("search", "min"),
    ("search", "search poll, most us"): ("search", "max"),
    ("lost-token", "from the slot start, early us (scale 10 ms)"): ("slot", "min"),
    ("lost-token", "from the slot start, late us (scale 10 ms)"): ("slot", "max"),
    ("poll-rate", "tokens between polls, least (counted)"): ("poll_tokens", "min"),
    ("poll-rate", "tokens between polls, most (counted)"): ("poll_tokens", "max"),
    ("new-master", "tokens to a new master"): ("found_tokens", "max"),
    ("sole", "new master when alone, us"): ("sole_found", "max"),
    ("sole", "report when alone, us"): ("sole_outbox", "max"),
}
LIMITS1 = {"token_use": ("token", 15_000), "use": ("poll-answer", 15_000),
           "reply": ("postponed/reply", 250_000), "outbox_tokens": ("outbox", bus.V_OUTBOX_TOKENS),
           "deferred_tokens": ("deferred", bus.V_DEFERRED_TOKENS1)}


def guarantees(seed):
    plan = bus.draw(1, seed)
    log = bus.fly(1, plan, "reference")
    result, _, verdict = bus.evaluate(log, plan)
    if verdict != "pass":
        raise SystemExit(f"reference failed seed {seed}: {result}")
    slow = [e for e in plan["events"] if e["kind"] == "req" and e["point"] >= 0x80]
    frames, other = bus.parse(log)
    reads = [(t, int(w[0]), int(w[1])) for t, k, w in other if k == "READ"]
    reqs = [f for f in frames if f[2] != "fw" and f[3] == bus.DER and f[4] == plan["ts"]
            and f[7] and len(f[6]) == 3 and f[6][1] >= 0x80]
    outs = [e for e in plan["events"] if e["kind"] == "out"]

    def sent_time(o):
        return next((f[0] for f in frames if f[2] == "fw" and f[3] == bus.DATA
                     and f[4] == o["dst"] and f[6] == bytes(o["data"]) and f[0] >= o["t"]), None)

    waiting = spanning = False
    for f in reqs:
        t_req, point = f[1], f[6][1]
        ready = [t for t, p, _ in reads if p == point and t >= t_req]
        if not ready:
            continue
        t_read = ready[0]
        for o in outs:
            sent = sent_time(o)
            if t_req <= o["t"] <= t_read and (sent is None or sent > t_read):
                waiting = True
        token = any(fr[2] != "fw" and fr[7] and fr[3] == bus.TOKEN and fr[4] == plan["ts"]
                    and fr[0] >= t_req and fr[1] <= t_read for fr in frames)
        poll = any(fr[2] != "fw" and fr[7] and fr[3] == bus.PFM and fr[4] == plan["ts"]
                   and fr[0] >= t_req and fr[1] <= t_read for fr in frames)
        spanning |= token and poll
    return len(slow) >= 2, waiting, spanning


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=200)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    bases = (1, 50001)
    q1 = {(b, k): 0 for b in bases for k in ("slow", "wait", "span")}
    margins = {k: [None, None] for k in LIMITS1}
    q3 = {n: {"caught": {b: 0 for b in bases}, "existing": {b: 0 for b in bases},
              "allold": {b: 0 for b in bases}, "seed": {}} for n in Q3}
    q4 = {n: {b: 0 for b in bases} for n in Q4}
    for base in bases:
        for seed in range(base, base + a.seeds):
            slow, waiting, spanning = guarantees(seed)
            q1[base, "slow"] += slow
            q1[base, "wait"] += waiting
            q1[base, "span"] += spanning
            plan = bus.draw(1, seed)
            for name in Q3:
                result, _, verdict = bus.evaluate(bus.fly(1, plan, name), plan)
                failed = {c for c, w in result.items() if w}
                if verdict != "pass":
                    q3[name]["caught"][base] += 1
                if failed & EXISTING:
                    q3[name]["existing"][base] += 1
                if failed & ALL_OLD:
                    q3[name]["allold"][base] += 1
                if seed in (1, 2):
                    q3[name]["seed"][seed] = sorted(failed)
            for name in Q4:
                result, _, verdict = bus.evaluate(bus.fly(1, plan, name), plan)
                q4[name][base] += verdict == "pass"
    # reference margins: a second reference pass would be 400 simulations; reuse the first run's
    # measures by re-flying the reference only when --seeds is small is not needed: do it now.
    for base in bases:
        for seed in range(base, base + a.seeds):
            plan = bus.draw(1, seed)
            _, meas, _ = bus.evaluate(bus.fly(1, plan, "reference"), plan)
            for name, (sense) in LIMITS1.items():
                vals = meas.get(name)
                if not vals:
                    continue
                v = max(vals)
                cur = margins[name]
                if cur[0] is None or v > cur[0]:
                    margins[name] = [v, seed]
    rows = ["section\titem\tcol1\tcol2\tcol3\tcol4\tcol5\tcol6\tcol7"]

    def emit(*cols):
        rows.append("\t".join(str(x) for x in cols))

    total = 2 * a.seeds
    for key, label in (("slow", "slow_requests>=2"), ("wait", "report_waits_through_read"),
                       ("span", "read_spans_token_and_poll")):
        emit("q1", label, q1[1, key], q1[50001, key], q1[1, key] + q1[50001, key], total)
    for name in ("token_use", "use", "reply", "outbox_tokens", "deferred_tokens"):
        worst, seed = margins[name]
        check, limit = LIMITS1[name]
        m = (limit - worst) / limit
        emit("q2", check, limit, worst, seed, f"{m:.4f}")
    for name in Q3:
        c = q3[name]["caught"]
        e = q3[name]["existing"]
        o = q3[name]["allold"]
        emit("q3", name, ",".join(q3[name]["seed"].get(1, [])) or "-",
             ",".join(q3[name]["seed"].get(2, [])) or "-",
             c[1] + c[50001], c[1], c[50001], e[1] + e[50001], o[1] + o[50001])
    for name in Q4:
        p = q4[name]
        emit("q4", name, p[1], p[50001], p[1] + p[50001])
    # Q6: docs/margins.json's seeds (1..10, 50001..50010) on the model, both levels
    file_margins = json.loads((ROOT / "docs/margins.json").read_text())["margins"]
    mseeds = (*range(1, 11), *range(50001, 50011))
    model_meas = {}
    for level in (1, 2):
        for seed in mseeds:
            plan = bus.draw(level, seed)
            _, meas, _ = bus.evaluate(bus.fly(level, plan, "reference"), plan)
            bucket = model_meas.setdefault(level, {})
            for k, vals in meas.items():
                bucket[k] = max(bucket.get(k, -10**18), max(vals))
    diffs = 0
    for row in file_margins:
        key = (row["check"], row["quantity"])
        if key not in MEASURE:
            continue
        name, sense = MEASURE[key]
        model = model_meas[row["level"]].get(name)
        equal = model == row["worst"]
        diffs += not equal
        emit("q6", f"l{row['level']}:{row['check']}", row["quantity"], row["worst"],
             model if model is not None else "-", "equal" if equal else "diff")
    # reference-l2 measures at 6e0d9d3b against the model now, on margins.json's 20 level-2 seeds
    old_src = subprocess.check_output(["git", "show", "6e0d9d3b:trusted/model/bus.py"], cwd=ROOT, text=True)
    with tempfile.TemporaryDirectory() as td:
        old_path = Path(td) / "bus_old.py"
        old_path.write_text(old_src)
        spec = importlib.util.spec_from_file_location("bus_old_bn07", old_path)
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
    old_meas = {}
    for seed in mseeds:
        plan = old.draw(2, seed)
        _, meas, _ = old.evaluate(old.fly(2, plan, "reference"), plan)
        for k, vals in meas.items():
            old_meas[k] = max(old_meas.get(k, -10**18), max(vals))
    union = set(old_meas) | set(model_meas[2])
    equal = sum(old_meas.get(k) == model_meas[2].get(k) for k in union)
    emit("q6_old", "level2_seeds20_vs_6e0d9d3b", len(union), equal, "diff", len(union) - equal)
    text = "\n".join(rows) + "\n"
    print(text, end="")
    print(f"\nq6 rows differing from docs/margins.json: {diffs}; level2 old/new equal: {equal}")
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())