#!/usr/bin/env python3
"""Host twin of the HALO flight-computer command path and science receive timing.

The real firmware runs an ``uplink`` thread (priority 4) that takes CMD and SCI frames from
``rx_q`` and executes commands, and a ``telemetry`` thread (priority 8) that drains the two-slot
science pool.  This twin models only that command-path timing: it compiles nothing for Arm,
starts no Renode, and takes its event times from the trusted BC plan.

    halo_twin.py --mutant ack_slow --level 1 --phase 1250
    halo_twin.py --tree ~/lab-audit/halo/reference/firmware --level 2 --phase 8750

How HALO_PHASE_US enters: BC ``plan_build_events_phase`` adds the phase to every uplink command
stamp (CAL, script CMD, DUMP_LOG, TRACE) and not to the science block stamps.  The twin adds the
same shift to the CAL times before simulating when a command sleeps in the uplink thread.

What is modelled:
  * a ``k_msleep`` in ``execute_cmd()`` on a HALO_OP_CAL command (ack_slow): while the uplink
    thread sleeps, arriving SCI blocks wait in the 24-entry rx_q; at wake the uplink thread runs
    before telemetry and posts all queued blocks at once, so blocks beyond the two free pool
    slots are dropped;
  * the CAL ACK latency (sleep + the 0.9 ms BC->FC->BC path measured on hc23) for uplink.

Other checks (HK, meteo, dump and trace) are phase-independent for a deferred-uplink tree and are
not judged here.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mutant_tree  # noqa: E402

REPO = Path(__file__).resolve().parents[2]

METEO_MS = 100
SCI_SLOTS = 2
RX_Q_LEN = 24
CMD_PATH_MS = 0.9  # BC send -> FC command arrival + FC ACK -> BC receive, outside the sleep
ACK_LIMIT_MS = 50.0

# trusted/bc/src/plan.h
PLAN_BLOCK_COUNT = 258
PLAN_FIRST_PASS = 8
PLAN_SECOND_PASS_FIRST = 208
PLAN_SECOND_PASS_COUNT = 50
PLAN_FIRST_US = 500_000
PLAN_SLOW_STEP_US = 200_000
PLAN_FAST_FIRST_US = 2_000_000
PLAN_FAST_STEP_US = 20_000
PLAN_LAST_US = 8_980_000
PLAN_CMD_COUNT_BURST = 160
PLAN_CAL_L1 = (3_000_000, 3_500_000, 4_000_000)
PLAN_CAL_L2 = (3_000_000, 3_500_000, 4_000_000, 8_500_000)


def plan_science_blocks() -> list[tuple[int, int]]:
    """(block, send time us) in send order, as trusted/bc/src/plan.c builds them."""
    blocks: list[tuple[int, int]] = []
    for i in range(PLAN_FIRST_PASS):
        blocks.append((i, PLAN_FIRST_US + i * PLAN_SLOW_STEP_US))
    for b in range(PLAN_SECOND_PASS_FIRST - PLAN_FIRST_PASS):
        blocks.append((PLAN_FIRST_PASS + b, PLAN_FAST_FIRST_US + b * PLAN_FAST_STEP_US))
    for b in range(PLAN_SECOND_PASS_COUNT):
        blocks.append((PLAN_SECOND_PASS_FIRST + b,
                       PLAN_LAST_US - (PLAN_SECOND_PASS_COUNT - 1 - b) * PLAN_FAST_STEP_US))
    assert len(blocks) == PLAN_BLOCK_COUNT
    return blocks


def plan_cal_commands(level: int, phase_us: int) -> list[tuple[int, int]]:
    """(command id, BC send time us) of the CAL commands, ids after the script commands."""
    cal_times = PLAN_CAL_L1 if level == 1 else PLAN_CAL_L2
    script_cmds = PLAN_CMD_COUNT_BURST if level == 1 else PLAN_CMD_COUNT_BURST + 6 + 3
    return [(script_cmds + 1 + i, t + phase_us) for i, t in enumerate(cal_times)]


def total_cmds(level: int) -> int:
    script = PLAN_CMD_COUNT_BURST if level == 1 else PLAN_CMD_COUNT_BURST + 6 + 3
    cal = len(PLAN_CAL_L1 if level == 1 else PLAN_CAL_L2)
    dump = 0 if level == 1 else 2
    return script + cal + dump + 1


def tree_text(repo: Path, name: str, rel: str) -> str:
    """Source file of a row, with its mutant patch applied when it is a patch row."""
    base = mutant_tree.base_of(repo, name)
    path = base / rel
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    patch = repo / "trusted" / "mutations" / f"{name}.patch"
    if name in ("starter", "reference") or not patch.is_file():
        return text
    hunks = mutant_tree.parse_patch(patch.read_text(encoding="utf-8")).get(rel, [])
    if not hunks:
        return text
    src = text.splitlines(keepends=True)
    out: list[str] = []
    cur = 0
    for start, old, new in sorted(hunks, key=lambda h: h[0]):
        pos = max(start - 1, 0)
        out += src[cur:pos] + new
        cur = pos + len(old)
    return "".join(out + src[cur:])


def command_sleeps_text(text: str) -> dict[str, int]:
    """Sleep in microseconds inside execute_cmd(), keyed by op name."""
    if "uplink_thread" not in text:
        raise ValueError("this tree executes commands in the interrupt, not in the uplink thread")
    m = re.search(r"static void execute_cmd\b.*?\n\}", text, re.S)
    if m is None:
        raise ValueError("no execute_cmd() in src/uplink.c")
    body = m.group(0)
    sleeps: dict[str, int] = {}
    for op_name, op_value in (("HALO_OP_CAL", "CAL"), ("HALO_OP_NOP", "NOP"),
                              ("HALO_OP_TRACE", "TRACE"), ("HALO_OP_DUMP_LOG", "DUMP_LOG")):
        block = re.search(rf"if\s*\(m->op\s*==\s*{op_name}\)\s*\{{(.*?)\}}", body, re.S)
        if block:
            ms = re.search(r"k_msleep\((\d+)\)", block.group(1))
            if ms:
                sleeps[op_value] = int(ms.group(1)) * 1000
    return sleeps


def command_sleeps(repo: Path, name: str) -> dict[str, int]:
    return command_sleeps_text(tree_text(repo, name, "src/uplink.c"))


def sim_science(level: int, phase_us: int, sleep_us: int) -> list[int]:
    """Blocks dropped from the two-slot science pool by a CAL sleep in the uplink thread."""
    blocks = plan_science_blocks()
    arrival_us = int(CMD_PATH_MS * 500)
    missing: list[int] = []
    for _, send_us in plan_cal_commands(level, phase_us):
        start = send_us + arrival_us
        end = start + sleep_us
        queued = [b for b, t in blocks if start <= t < end]
        # The uplink thread (prio 4) drains rx_q on wake before telemetry (prio 8) can take a
        # block out; only two pool slots are free, so any further queued block has no slot.
        missing += queued[SCI_SLOTS:]
    return sorted(set(missing))


def build_result(name: str, level: int, phase: int, sleeps: dict[str, int],
                 missing: list[int]) -> dict[str, object]:
    failed: list[str] = []
    checks: dict[str, tuple[bool, str]] = {}
    blocks = len(plan_science_blocks())
    if missing:
        failed.append("science")
        checks["science"] = (
            False,
            f"{blocks - len(missing)}/{blocks} blocks ok; missing blocks "
            + ", ".join(str(b) for b in missing),
        )
    else:
        checks["science"] = (True, f"{blocks}/{blocks} blocks ok, within the size and latency bounds")
    cals = plan_cal_commands(level, phase)
    cmd_total = total_cmds(level)
    late = [(cid, sleeps.get("CAL", 0) / 1000.0 + CMD_PATH_MS) for cid, _ in cals]
    if any(lat > ACK_LIMIT_MS for _, lat in late):
        failed.append("uplink")
        checks["uplink"] = (
            False,
            f"{cmd_total} CMD, {cmd_total} ACK; ACK over 50 ms: "
            + ", ".join(f"id {cid} {lat:.1f} ms" for cid, lat in late if lat > ACK_LIMIT_MS),
        )
    else:
        checks["uplink"] = (
            True,
            f"{cmd_total} CMD acked once, in order, within 50 ms, param_crc matches",
        )
    return {"mutant": name, "level": level, "phase": phase, "failed": failed, "checks": checks}


def predict(repo: Path, name: str, level: int, phase_us: int) -> dict[str, object]:
    sleeps = command_sleeps(repo, name)
    missing = sim_science(level, phase_us, sleeps.get("CAL", 0))
    return build_result(name, level, phase_us, sleeps, missing)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mutant", help="row name from trusted/mutations/EXPECTED")
    ap.add_argument("--tree", type=Path, help="a firmware tree directory")
    ap.add_argument("--level", type=int, choices=(1, 2), required=True)
    ap.add_argument("--phase", type=int, required=True, help="HALO_PHASE_US, 0..9999")
    ap.add_argument("--repo", type=Path, default=REPO)
    args = ap.parse_args()
    if (args.mutant is None) == (args.tree is None):
        ap.error("give exactly one of --mutant or --tree")
    if not 0 <= args.phase <= 9999:
        ap.error("--phase must be 0..9999")
    if args.tree is not None:
        name = str(args.tree)
        try:
            text = (args.tree / "src/uplink.c").read_text(encoding="utf-8")
            sleeps = command_sleeps_text(text)
        except (OSError, ValueError) as exc:
            print(f"halo_twin: {args.tree}: {exc}", file=sys.stderr)
            return 2
        missing = sim_science(args.level, args.phase, sleeps.get("CAL", 0))
        result = build_result(name, args.level, args.phase, sleeps, missing)
    else:
        name = args.mutant
        try:
            result = predict(args.repo, name, args.level, args.phase)
        except (ValueError, mutant_tree.PatchError) as exc:
            print(f"halo_twin: {name}: {exc}", file=sys.stderr)
            return 2
    print(f"{name} level={args.level} phase={args.phase} failed=" + (",".join(result["failed"]) or "-"))
    for cid in ("science", "uplink"):
        ok, detail = result["checks"][cid]
        print(f"{cid}: {'PASS' if ok else 'FAIL'} {detail}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
