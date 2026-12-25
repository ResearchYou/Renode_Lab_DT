#!/usr/bin/env python3
"""Summarise the cs01 spike logs: recovery times, per-node counts, MRAM/RAM counters."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

BUS_IDS = ("t", "tx100", "tx110", "txerr", "bad", "rx300", "rx301", "rx310", "rx311",
           "rxother", "state", "tec", "rec")
RADIO_IDS = ("t", "cmds", "ans", "rx100", "rx110", "gap100", "gap110", "gap_ans",
             "dup100", "dup110", "bad", "txerr", "state", "tec", "rec")
OBC_IDS = ("t", "boots", "answers", "commands", "reports", "missed", "bitflip",
           "ram_ticks", "ram_boots", "rx100", "rx110", "rx300", "rx301", "rxother",
           "bad", "txerr", "state", "tec", "rec")
BOOT_IDS = ("boots", "commands", "reports", "bitflip", "missed", "ram_ticks",
            "ram_boots", "setup_bad")


def fields(line: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for tok in line.split():
        if "=" in tok:
            k, v = tok.split("=", 1)
            try:
                out[k] = int(v)
            except ValueError:
                out[k] = v  # type: ignore[assignment]
    return out


def read_lines(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return [ln.strip() for ln in path.read_text(errors="replace").splitlines() if ln.strip()]


def parse_driver(path: Path) -> dict:
    cuts, holds, releases = {}, {}, {}
    raw = []
    for line in read_lines(path):
        raw.append(line)
        f = fields(line)
        if line.startswith("CUT "):
            cuts[int(f["idx"])] = f
        elif line.startswith("HOLD "):
            holds[int(f["idx"])] = f
        elif line.startswith("RELEASE "):
            releases[len(releases) + 1] = f
    return {"cuts": cuts, "holds": holds, "releases": releases, "raw": raw}


def parse_status(path: Path, prefix: str, ids: tuple[str, ...]) -> list[dict]:
    rows = []
    for line in read_lines(path):
        if line.startswith(prefix + " "):
            f = fields(line)
            rows.append({k: f.get(k) for k in ids})
    return rows


def parse_boots(path: Path) -> list[dict]:
    """Split the OBC log at each BOOT line (one list of lines per boot)."""
    segs: list[list[str]] = []
    for line in read_lines(path):
        if line.startswith("BOOT "):
            segs.append([line])
        elif segs:
            segs[-1].append(line)
    return segs


def parse_radio_events(path: Path) -> dict:
    cmds, answers = [], []
    for line in read_lines(path):
        if line.startswith("CMD "):
            cmds.append(fields(line))
        elif line.startswith("ANS "):
            answers.append(fields(line))
    return {"cmds": cmds, "answers": answers}


def summarize(run_dir: Path) -> dict:
    run_dir = Path(run_dir)
    drv = parse_driver(run_dir / "driver.log")
    bus_rows = parse_status(run_dir / "bus.log", "BUS", BUS_IDS)
    radio_rows = parse_status(run_dir / "radio.log", "RADIO", RADIO_IDS)
    obc_rows = parse_status(run_dir / "obc.log", "OBC", OBC_IDS)
    boots = parse_boots(run_dir / "obc.log")
    rev = parse_radio_events(run_dir / "radio.log")

    cuts = drv["cuts"]
    releases = drv["releases"]
    per_cut = {}
    for idx in sorted(cuts):
        c = cuts[idx]
        cut_ms = int(c["t_ms"])
        radio_t = int(c["radio_t"])
        hold = drv["holds"].get(idx, {})
        rel_ms = int(hold.get("release_ms", cut_ms + 300))
        rel_drv = None
        for r in releases.values():
            if abs(int(r["t_ms"]) - rel_ms) <= 2:
                rel_drv = r
        actual_hold = int(rel_drv["t_ms"]) - cut_ms if rel_drv else rel_ms - cut_ms
        release_ms = int(rel_drv["t_ms"]) if rel_drv else rel_ms
        # OBC boot segment after this cut is boots[idx] (0-based: first boot = 0)
        seg = boots[idx] if idx < len(boots) else []
        first_rep = {}
        first_ans = {}
        boot_info = {}
        for line in seg:
            if line.startswith("BOOT "):
                boot_info = fields(line)
            elif line.startswith("EVT first_report "):
                first_rep = fields(line)
            elif line.startswith("EVT first_answer "):
                first_ans = fields(line)
        # Report recovery from the first report's bus sequence: bus sends seq 0 at 500 ms
        # and one pair every 100 ms.
        rep_recovery = None
        last100 = int(first_rep.get("last100", 0) or 0)
        last110 = int(first_rep.get("last110", 0) or 0)
        seq_plus_1 = max(last100, last110) if max(last100, last110) else 0
        if seq_plus_1 > 0:
            rep_abs_ms = 500 + 100 * (seq_plus_1 - 1)
            rep_recovery = rep_abs_ms - release_ms
        # Answer recovery on the radio's continuous clock.
        next_ans = None
        for a in rev["answers"]:
            if int(a.get("n", -1)) > int(c["ans"]):
                next_ans = a
                break
        ans_recovery = None
        if next_ans is not None:
            radio_release = radio_t + actual_hold
            ans_recovery = int(next_ans["t"]) - radio_release
        per_cut[str(idx)] = {
            "cut_ms": cut_ms,
            "cut_radio_t": radio_t,
            "release_ms": release_ms,
            "hold_ms": actual_hold,
            "bitflip_val_after": int(hold.get("bitflip_val", 0)),
            "first_report_obc_uptime_ms": first_rep.get("t"),
            "report_recovery_ms": rep_recovery,
            "first_answer_obc_uptime_ms": first_ans.get("t"),
            "answer_recovery_ms": ans_recovery,
            "next_answer": next_ans.get("n") if next_ans else None,
            "boot_after": boot_info,
        }

    # Values just before each cut from the OBCANS lines (n=5, n=40).
    before = {}
    for ai, n in enumerate((5, 40), start=1):
        for seg in boots:
            found = None
            for line in seg:
                if line.startswith("OBCANS "):
                    f = fields(line)
                    if f.get("n") == n:
                        found = f
            if found:
                before[str(ai)] = found
    cut_table = {}
    for i in (1, 2):
        b = before.get(str(i), {})
        seg_after = boots[i] if i < len(boots) else []
        boot_after = fields(seg_after[0]) if seg_after else {}
        cut_table[str(i)] = {
            "before": {k: b.get(k) for k in ("n", "boots", "commands", "reports",
                                             "bitflip", "missed", "ram_ticks", "ram_boots")},
            "after_boot": {k: boot_after.get(k) for k in BOOT_IDS},
        }

    # OBC cumulative bad/txerr across all boot segments (last OBC line of each segment).
    obc_bad = 0
    obc_txerr = 0
    for seg in boots:
        last = None
        for line in seg:
            if line.startswith("OBC "):
                last = fields(line)
        if last:
            obc_bad += int(last.get("bad", 0) or 0)
            obc_txerr += int(last.get("txerr", 0) or 0)

    last_bus = bus_rows[-1] if bus_rows else {}
    last_radio = radio_rows[-1] if radio_rows else {}
    last_obc = obc_rows[-1] if obc_rows else {}
    final = {
        "bus": last_bus,
        "radio": last_radio,
        "obc_last_boot": last_obc,
        "obc_total_bad_over_boots": obc_bad,
        "obc_total_txerr_over_boots": obc_txerr,
        "boots_seen": len(boots),
    }
    # Count all ANS lines per answer command and validate 5-frame answer accounting.
    return {
        "run_dir": str(run_dir),
        "driver": {"driver_cuts": len(drv["cuts"]), "releases": len(drv["releases"]),
                   "raw": drv["raw"][:30]},
        "cuts": per_cut,
        "counter_table": cut_table,
        "final": final,
        "radio_answers_seen": len(rev["answers"]),
        "radio_commands_seen": len(rev["cmds"]),
    }


def verdict(s: dict) -> tuple[bool, list[str]]:
    reasons = []
    cuts = s["cuts"]
    if len(cuts) != 2:
        reasons.append(f"only {len(cuts)} cuts observed")
    for idx, c in cuts.items():
        if c["report_recovery_ms"] is None or c["report_recovery_ms"] >= 2000:
            reasons.append(f"cut {idx} report recovery {c['report_recovery_ms']} ms")
        if c["answer_recovery_ms"] is None or c["answer_recovery_ms"] >= 2000:
            reasons.append(f"cut {idx} answer recovery {c['answer_recovery_ms']} ms")
    final = s["final"]
    bus = final.get("bus", {})
    radio = final.get("radio", {})
    for name, row in (("bus", bus), ("radio", radio)):
        for key in ("bad", "txerr", "rxother"):
            if row.get(key) not in (None, 0):
                reasons.append(f"{name} {key}={row.get(key)}")
        if row.get("gap100", 0) or row.get("gap110", 0) or row.get("gap_ans", 0):
            reasons.append(f"{name} gaps {row.get('gap100')}/{row.get('gap110')}/{row.get('gap_ans')}")
    if bus.get("rx301") != 4 * (bus.get("rx300") or 0) \
            or bus.get("rx311") != 4 * (bus.get("rx310") or 0):
        reasons.append("bus command/answer frame counts not 1:4")
    if final.get("boots_seen") != 3:
        reasons.append(f"boots seen {final.get('boots_seen')} != 3")
    if final.get("obc_total_bad_over_boots"):
        reasons.append(f"obc bad {final['obc_total_bad_over_boots']}")
    ct = s["counter_table"]
    for i in ("1", "2"):
        b, a = ct[i]["before"], ct[i]["after_boot"]
        if not b or not a:
            reasons.append(f"missing counter values for cut {i}")
            continue
        if a.get("boots") != b.get("boots", 0) + 1:
            reasons.append(f"cut {i} boots did not increment")
        if a.get("commands") != b.get("commands"):
            reasons.append(f"cut {i} commands did not continue")
        if a.get("reports") != b.get("reports"):
            reasons.append(f"cut {i} reports did not continue")
        if a.get("ram_ticks") != 0xA5A5A5A5 or a.get("ram_boots") != 0xA5A5A5A5:
            reasons.append(f"cut {i} RAM counters not the fill value: {a.get('ram_ticks')}/{a.get('ram_boots')}")
    return (not reasons), reasons


def text_report(s: dict) -> str:
    ok, reasons = verdict(s)
    out = []
    out.append(f"RESULT {'PASS' if ok else 'FAIL'}  run_dir={s['run_dir']}")
    out.append("cuts:")
    for idx, c in s["cuts"].items():
        out.append(
            f"  cut {idx}: cut_ms={c['cut_ms']} hold_ms={c['hold_ms']} release_ms={c['release_ms']} "
            f"bitflip_after={c['bitflip_val_after']} "
            f"report_recovery_ms={c['report_recovery_ms']} "
            f"answer_recovery_ms={c['answer_recovery_ms']} (next_answer={c['next_answer']}) "
            f"obc_first_report_uptime_ms={c['first_report_obc_uptime_ms']} "
            f"obc_first_answer_uptime_ms={c['first_answer_obc_uptime_ms']}")
    out.append("counters before/after cuts:")
    for i in ("1", "2"):
        ct = s["counter_table"][i]
        out.append(f"  cut {i} before: {json.dumps(ct['before'], sort_keys=True)}")
        out.append(f"  cut {i} boot after: {json.dumps(ct['after_boot'], sort_keys=True)}")
    out.append("final counters:")
    off = (int(s["final"]["radio"].get("t") or 0) + 1000) // 1000 - 1
    out.append(f"  bus (t={s['final']['bus'].get('t')}): {json.dumps(s['final']['bus'], sort_keys=True)}")
    out.append(f"  radio (t={s['final']['radio'].get('t')}): {json.dumps(s['final']['radio'], sort_keys=True)}")
    out.append(f"  obc last boot: {json.dumps(s['final']['obc_last_boot'], sort_keys=True)}")
    out.append(f"  obc totals over {s['final']['boots_seen']} boots: "
               f"bad={s['final']['obc_total_bad_over_boots']} txerr={s['final']['obc_total_txerr_over_boots']}")
    out.append(f"  radio commands seen={s['radio_commands_seen']} answers seen={s['radio_answers_seen']}")
    out.append("verdict_reasons: " + ("none" if not reasons else "; ".join(reasons)))
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--strict", action="store_true", help="exit 1 if verdict fails")
    args = ap.parse_args()
    s = summarize(args.run_dir)
    print(text_report(s), end="")
    if args.json:
        args.json.write_text(json.dumps(s, indent=2) + "\n")
    if args.strict:
        ok, _ = verdict(s)
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())