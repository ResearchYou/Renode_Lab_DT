"""check_smoke.py against synthetic node logs.

    python3 -m pytest -q trusted/tools/tests

The fixture builds a clean 30 virtual second run (every reply on its fixed delay, every STATE
line equal); every test breaks one thing in it.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

import check_smoke

TOOLS = Path(__file__).resolve().parent.parent
CHECKER = TOOLS / "check_smoke.py"
MASKS = {1: 0x01, 2: 0x04, 3: 0x00, 4: 0x02, 5: 0x17}
SEEN_MASK = 0x17  # what the checker wants in every BOOT line
REPLY_MS = {1: 8, 2: 12, 3: 6, 4: 15, 5: 10}
AIR_US = 573
UINT64_MAX = 2**64 - 1
CRC = "0000"  # the checker never verifies CRCs
T35_US = 2005
REQUEST_GAP_US = 50_000  # the master's own wait for a reply

SPLIT_US = 22_000_000
SPLIT_REQUEST = "0304000000013028"  # the 1-value n3 read the master stalls in at 22 s

# (start us, unit, request hex) of the master, the same frame types as the real script
SCRIPT = [
    # the mirror write: 17 bytes, FC 0x10, five registers at 0x0002, 10 data bytes
    (500_000, 5, "0510000200050a0000000000000000031b"),
    (700_000, 1, "010400000003"),
    (1_000_000, 2, "020400000002"),
    (6_000_000, 2, "020600000007"),
    (9_200_000, 4, "040400000004"),
    # F3: the first two writes after 14 s get exception 6, the master retries 60 ms later
    (14_010_000, 2, "020600000104"),
    (14_070_000, 2, "020600000104"),
    (14_130_000, 2, "020600000104"),
    (9_400_000, 2, "0206000000c8"),
    (12_000_000, 4, "040400000004"),
    (20_000_000, 1, "010600000096"),
    # the unserved unit 9 at 21 s; the n3 poll follows (TIGHT_POLL_US)
    (21_000_000, 9, "0904000000013082"),
    (SPLIT_US, 3, SPLIT_REQUEST),
]
TIGHT_US = 21_000_000  # the unit-9 read of the tight-gap event
# the event's n3 poll, 1200 us after the read: over T1.5, under T3.5, so the bus sees one
# broken 16-byte frame and nobody answers (test_master case 5, smoke cz-aql5d-smoke2)
TIGHT_POLL_US = 21_001_200
TIGHT_POLL = "0304000000013028"
BROADCAST_US = 23_000_000
BROADCAST_REQUEST = "01060000003c"
FAULTS = [(1, 5_600_000, "F1"), (4, 9_000_000, "F2 phase=start"), (4, 12_000_000, "F2 phase=end"),
          (2, 14_010_000, "F3 n=1"), (2, 14_070_000, "F3 n=2"), (5, 26_400_000, "F5")]
BUSY_AT = {14_010_000, 14_070_000}
BUSY_REPLY = "{unit:02x}8606" + CRC


def reply_hex(unit: int, request: str) -> str:
    """A plausible reply: an echo for writes, `len` data bytes for reads. The slave's reply
    length is fixed by frame_layout, so the fixture's request counts need not match."""
    fc = int(request[2:4], 16)
    if fc in (0x05, 0x06):
        return request + CRC
    if fc == 0x10:
        return request[:12] + CRC  # unit, fc, start, quantity
    if fc in (0x03, 0x04):
        return f"{unit:02x}{fc:02x}04" + "0000" * (len(request) - 4) + CRC
    return f"{unit:02x}{fc:02x}" + CRC


# the n5 burst at about the 0.5 s mirror write: 5 bytes of its own, which the master takes as
# the write's answer and holds until its wait is over (no node echoes that write)
BURST_US = 501_700
BURST = "0501100005000a00010002"
# the mirror write's last byte: 19 bytes from 500_000 us, one airtime each
MIRROR_END = 500_000 + 19 * AIR_US


def is_silent(request: str, at: int) -> bool:
    """No node answers: unit 4 during F2."""
    return request in SILENT_REQUESTS and F2_START_US <= at < F2_END_US


F2_END_US = 12_000_000
F2_START_US = 9_000_000
SILENT_REQUESTS = {"040400000004", "030400000002"}  # n4 during F2


def build_logs() -> dict[int, list[str]]:
    """The master's log, the monitor's bus log and the five node logs, as a real run lays them
    out: a request whose unit stays silent ends in the master's TIMEOUT, and the bus carries
    its bytes all the same."""
    logs: dict[int, list[str]] = {unit: [] for unit in range(1, 6)}
    for unit in MASKS:
        logs[unit].append(f"N{unit} BOOT t=1000 unit={unit} faults=0x{SEEN_MASK:02x}")
    logs[3].append("N3 FAULT t=100000 id=none")

    requests = sorted(SCRIPT + [(BROADCAST_US, 1, BROADCAST_REQUEST)])
    master: list[str] = ["M t=-20000 BOOT"]
    sent: dict[int, list[str]] = {unit: [] for unit in range(1, 6)}
    last = -1
    for at, unit, request in requests:
        # the stall of the 22 s read adds a byte of wait, not of bus, to the read
        length = len(request) // 2 + (1 if at == SPLIT_US else 0)
        end = at + length * AIR_US
        if at == TIGHT_US:
            master.append(f"M t={at} SEND len={length} exc=0 hex={request}")
            master.append(f"M t={TIGHT_POLL_US} SEND len=8 exc=0 hex={TIGHT_POLL}")
            master.append(f"M t={TIGHT_POLL_US + REQUEST_GAP_US} TIMEOUT")
            sent[5].append(f"N5 FRAME t={at} len=16 st=SPLIT gap={at - last} hex={request}{TIGHT_POLL}")
            sent[3].append(f"N3 IDLE t={at} u=9 hex={request}{TIGHT_POLL}")
            last = TIGHT_POLL_US + 8 * AIR_US
            continue
        master.append(f"M t={at} SEND len={length} exc=0 hex={request}")
        if at == SPLIT_US:
            # a split request: never answered, the master reads its stall for the whole wait
            master.append(f"M t={end + 1000 + (16 - 8) * AIR_US + REQUEST_GAP_US} TIMEOUT")
            last = max(last, end)
            continue
        if is_silent(request, at):
            last = max(last, end)
            # nobody answers: the master gives up after its wait
            master.append(f"M t={max(last, end) + REQUEST_GAP_US} TIMEOUT")
            continue
        # the monitor is also a unit: it answers its own HMI write like any node
        muted = unit == 4 and F2_START_US <= at < F2_END_US
        last = print_reply(master, sent, unit, request, end + REPLY_MS[unit] * 1000, at in BUSY_AT, last, muted)
        if at == 500_000:
            # F5: the monitor's burst answers the mirror write early, the master holds it as the
            # answer and gives up after its wait
            master.append(f"M t={BURST_US} REPLY len=5 exc=0 hex={BURST}")
            master.append(f"M t={MIRROR_END + REQUEST_GAP_US} TIMEOUT")
            sent[5].append(f"N5 FRAME t={BURST_US} len=5 st=OK gap={BURST_US - MIRROR_END} hex={BURST}")

    logs[0] = master
    apply = "APPLY t=6000000 tick=600 unit=1 fc=06 addr=0 n=1 v=70"
    for unit in range(1, 6):
        logs[unit].append(f"N{unit} {apply}")
    for unit, at, text in FAULTS:
        logs[unit].append(f"N{unit} FAULT t={at} id={text}")
    for unit in range(1, 6):
        logs[unit].extend(sent[unit])
    # the 22 s stall: n3 read broken after its third byte, the monitor takes the rest of it as
    # a frame of its own, stamped 8 bytes in
    logs[3].append(f"N3 IDLE t={SPLIT_US + 3 * AIR_US} u=3 hex={SPLIT_REQUEST}")
    logs[3].append("N3 GAP_SPLIT t=22001719 len=8")
    # the monitor reads the 8-byte stall as one frame and stamps its last byte
    logs[5].append(f"N5 FRAME t={SPLIT_US + 8 * AIR_US} len=9 st=SPLIT gap=53000 hex={SPLIT_REQUEST}")
    for slot in range(150):
        for unit in range(1, 6):
            logs[unit].append(
                f"N{unit} STATE t={slot * 200_000 + 1234} tick={slot * 20} lvl=1500 flow=0 mt=250 fc=0 "
                f"dose=0 rg=80 cl=70 clt=70 ph=720 tb=80 ast=1 pump=0 en=0 valve=1 sp=0 ds=0 ovf=0 dry=0 starts=0")
    # the node writes its log in time order
    return {unit: sorted(lines, key=lambda line: int(line.split(" t=")[1].split()[0])) for unit, lines in logs.items()}


def print_reply(master: list[str], sent: dict[int, list[str]], unit: int, request: str, when: int,
                busy: bool, last: int, muted: bool = False, frame: bool = True) -> int:
    """Mirror the reply in the master's log, on the bus and in its unit's log; return the
    bus-free time. A muted unit still answers, its reply just lands next to the request; a
    `frame` of False is a reply in the middle of another frame (the 21 s n3 answer)."""
    reply = BUSY_REPLY.format(unit=unit) if busy else reply_hex(unit, request)
    master.append(f"M t={when} REPLY len={len(reply) // 2} exc={int(busy)} hex={reply}")
    if not muted:
        sent[unit].append(f"N{unit} SENT t={when} len={len(reply) // 2} hex={reply}")
    # the monitor only logs what reached the bus: not a frame dropped into a running one
    end = when + len(reply) // 2 * AIR_US
    if when >= last:
        sent[5].append(f"N5 FRAME t={when} len={len(reply) // 2} st=OK gap={when - last} hex={reply}")
    return end if frame else last


@pytest.fixture()
def run_dir(tmp_path: Path) -> Path:
    for unit, lines in build_logs().items():
        (tmp_path / f"n{unit}.log").write_text("\n".join(lines) + "\n")
    return tmp_path


def run_checker(directory: Path) -> tuple[int, dict]:
    proc = subprocess.run([sys.executable, str(CHECKER), str(directory)], capture_output=True, text=True)
    assert proc.returncode in (0, 1), proc.stderr
    return proc.returncode, json.loads(proc.stdout)


def failed(result: dict) -> set[str]:
    return {entry["name"] for entry in result["items"] if not entry["ok"]}


def edit(directory: Path, unit: int, mutate: Callable[[list[str]], list[str]]) -> None:
    """Rewrite one log, n0.log (the master) included, line by line."""
    path = directory / f"n{unit}.log"
    path.write_text("\n".join(mutate(path.read_text().splitlines())) + "\n")


def test_clean_logs_pass(run_dir: Path) -> None:
    code, result = run_checker(run_dir)
    assert code == 0
    assert failed(result) == set()


@pytest.mark.parametrize("unit", [1, 3, 5])
def test_missing_boot_fails_boot(run_dir: Path, unit: int) -> None:
    edit(run_dir, unit, lambda lines: [line for line in lines if " BOOT " not in line])
    code, result = run_checker(run_dir)
    assert failed(result) == {"boot"}
    assert code == 1


def test_wrong_fault_mask_fails_boot(run_dir: Path) -> None:
    edit(run_dir, 2, lambda lines: [line.replace("faults=0x17", "faults=0x04") for line in lines])
    _, result = run_checker(run_dir)
    assert failed(result) == {"boot"}


@pytest.mark.parametrize("old,new", [("fc=06", "fc=05"), ("v=70", "v=71"), ("tick=600", "tick=602")])
def test_diverging_apply_is_reported(run_dir: Path, old: str, new: str) -> None:
    edit(run_dir, 4, lambda lines: [line.replace(old, new) if " APPLY " in line else line for line in lines])
    _, result = run_checker(run_dir)
    assert failed(result) == {"apply_consistent"}
    entry = next(entry for entry in result["items"] if entry["name"] == "apply_consistent")
    assert entry["detail"]["first_difference"] == 0


@pytest.mark.parametrize("tick", [599, 601])
def test_one_tick_apart_apply_is_accepted(run_dir: Path, tick: int) -> None:
    """A write whose start sits within the 100 us clock quantum of a plant step is applied
    one tick apart on two nodes (aql5c-pfx, 6.11 s)."""
    edit(run_dir, 4, lambda lines: [line.replace("tick=600 ", f"tick={tick} ") if " APPLY " in line else line
                                    for line in lines])
    _, result = run_checker(run_dir)
    assert failed(result) == set()


def test_diverging_state_is_reported(run_dir: Path) -> None:
    edit(run_dir, 2, lambda lines: [line.replace("lvl=1500", "lvl=1512") for line in lines])
    _, result = run_checker(run_dir)
    assert failed(result) == {"state_consistent"}
    entry = next(entry for entry in result["items"] if entry["name"] == "state_consistent")
    assert entry["detail"]["max_difference"] == 12


STATE_AFTER = 620  # the slot whose rows a one-tick-apart apply at tick 600 changes


def unwritten(lines: list[str]) -> list[str]:
    """The same rows with no write at all: level sinking in the previous rows and the plant
    standing still from the slot on (refuel at 24 s, nothing moving)."""
    out = []
    for line in lines:
        if " STATE " in line:
            tick = int(line.split("tick=")[1].split()[0])
            if tick == STATE_AFTER:
                line = line.replace("lvl=1500", "lvl=1490").replace("flow=0 ", "flow=500 ")
            elif tick > STATE_AFTER:
                line = line.replace("lvl=1490 ", "lvl=1490 ").replace("flow=500 ", "flow=500 ")
                lvl = int(line.split("lvl=")[1].split()[0])
                first_lvl = STATE_FIRST
                if lvl != first_lvl:
                    line = line.replace(f"lvl={lvl}", f"lvl={first_lvl}")
                line = line.replace("flow=500", "flow=500")
        out.append(line)
    return out


STATE_FIRST = 0


def untouched(line: str) -> str:
    tick = int(line.split("tick=")[1].split()[0]) if " STATE " in line else -1
    return ""


def node_rows(unit: int, apply_tick: int | None = None, written: bool = True, flow: int = 0) -> list[str]:
    """One node's rows: with `written` the level and (from `flow`) flow a write at 6.0 s leaves
    behind, on that node alone (18.6 of the 160 registers one step can move), and optionally an
    APPLY one tick off."""
    lines = build_logs()[unit]
    start = next(index for index in range(len(lines))
                 if " STATE " in lines[index] and int(lines[index].split("tick=")[1].split()[0]) == STATE_AFTER)
    before, after = lines[start].split("lvl=1500 flow=0 ", 1)
    for row in range(start, start + 3):
        level, now = ("1490", flow) if written else ("1490", 0)
        lines[row] = f"{before}lvl={1489 if row == start and written else level} flow={now} {after}"
    if apply_tick is not None:
        lines.append(f"N{unit} APPLY t=6000000 tick={apply_tick} unit=1 fc=06 addr=0 n=1 v=70")
    return lines


def test_state_difference_from_a_one_tick_apart_apply_is_accepted(run_dir: Path) -> None:
    """The apply at 6.0 s starts within the 100 us quantum of plant step 600, so n4 applies it a
    tick later than the others and its flow, up to then zero, jumps 170 on n4 alone."""
    for unit in MASKS:
        (run_dir / f"n{unit}.log").write_text("\n".join(node_rows(unit, 601 if unit == 4 else 600)) + "\n")
    _, result = run_checker(run_dir)
    assert failed(result) == set()


def test_state_difference_without_the_apply_fails(run_dir: Path) -> None:
    """n4's view alone stops rising (level 1490, n4) with no apply to explain it."""
    for unit in MASKS:
        (run_dir / f"n{unit}.log").write_text("\n".join(node_rows(unit, written=unit != 4, flow=170 if unit == 4 else 93)) + "\n")
    _, result = run_checker(run_dir)
    assert "state_consistent" in failed(result)


@pytest.mark.parametrize("delta_ms", [-8, 8])
def test_late_or_early_reply_fails(run_dir: Path, delta_ms: int) -> None:
    """The n1 echo of the 6 s speed write arrives off its 8 ms delay (master time)."""
    def shift(lines: list[str]) -> list[str]:
        return [line.replace("M t=6000000 SEND", f"M t={6000000 + delta_ms * 1000} SEND") for line in lines]

    edit(run_dir, 0, shift)
    edit(run_dir, 5, lambda lines: [line.replace("t=6011768", f"t={6011768 + delta_ms * 1000}") for line in lines])
    _, result = run_checker(run_dir)
    assert "replies" in failed(result)


def test_missing_reply_fails(run_dir: Path) -> None:
    """n2 never answers the 6 s write: the master logs the SEND and no REPLY."""
    edit(run_dir, 0, lambda lines: [line for line in lines if " REPLY " not in line or "hex=0206000000070000" not in line])
    _, result = run_checker(run_dir)
    assert failed(result) == {"replies"}


def test_no_master_log_fails_faults_and_replies(tmp_path: Path) -> None:
    """Without n0.log the monitor frames are the only pairing source, but the reply delays are
    measured on the master's clock, so both replies and faults are unverifiable."""
    for unit, lines in build_logs().items():
        if unit:
            (tmp_path / f"n{unit}.log").write_text("\n".join(lines) + "\n")
    _, result = run_checker(tmp_path)
    assert {"faults", "replies"} <= failed(result), result


def test_same_fc_keeps_fc1_and_fc10_apart() -> None:
    """Hex text starts a frame with unit + high FC nibble only: 0510 (write) and 0501 (read
    answer) share 0501. The correct FC replay, the exception form and a wrong FC are told apart."""
    assert check_smoke.same_fc("0501", "0501100005" + "00" * 7)
    assert check_smoke.same_fc("0501", "0581")
    assert check_smoke.same_fc("0510", "0510000200050a0000000000000000031b")
    assert not check_smoke.same_fc("0510", "0501100005" + "00" * 7)
    assert not check_smoke.same_fc("0501", "0401")
    assert not check_smoke.same_fc("0501", "05")


def test_third_f1_fails_faults(run_dir: Path) -> None:
    edit(run_dir, 1, lambda lines: lines + ["N1 FAULT t=9000000 id=F1", "N1 FAULT t=9500000 id=F1"])
    _, result = run_checker(run_dir)
    assert failed(result) == {"faults"}


def test_answer_during_f2_fails_faults(run_dir: Path) -> None:
    """n4 answered its 9.2 s poll: the master has the REPLY it should not have."""
    answer = "M t=9236000 REPLY len=13 exc=0 hex=040408000a000a000a000a" + CRC
    edit(run_dir, 0, lambda lines: [answer if line == "M t=9253438 TIMEOUT" else line for line in lines])
    _, result = run_checker(run_dir)
    assert "faults" in failed(result), result


def without(words: str) -> Callable[[list[str]], list[str]]:
    """Drop every master line carrying a word (SEND, REPLY or TIMEOUT)."""
    return lambda lines: [line for line in lines if words not in line or not line.startswith("M t=")]


def inside_f2(lines: list[str]) -> set[int]:
    """Line numbers of the master's F2 window, from a SEND to the next SEND (the window is
    silent, so its SEND is the last line before the next unit's request)."""
    out: set[int] = set()
    for index, line in enumerate(lines):
        if line.startswith("M t=") and " hex=0404" in line and 9_000_000 <= int(line.split("t=")[1].split()[0]) < 12_000_000:
            out.add(index)
            nxt = index + 1
            while nxt < len(lines) and " SEND " not in lines[nxt]:
                out.add(nxt)
                nxt += 1
    return out


def only_hits(words: str) -> Callable[[list[str]], list[str]]:
    """Drop the master lines with a word inside the F2 window, keep every other line."""
    def mutate(lines: list[str]) -> list[str]:
        hits = inside_f2(lines)
        return [line for index, line in enumerate(lines) if words not in line or index not in hits]
    return mutate


def test_silent_n4_inside_f2_passes_faults(run_dir: Path) -> None:
    """F2 silences n4: its poll and answer leave n4's log and the master understands only its
    own TIMEOUT, but the SEND is still there."""
    quiet = lambda lines: [line for line in lines if "SENT" not in line]
    edit(run_dir, 4, quiet)
    edit(run_dir, 0, only_hits("REPLY"))  # keep TIMEOUT, drop the answer the master saw
    _, result = run_checker(run_dir)
    assert failed(result) == set()


def test_answer_inside_f2_fails_faults(run_dir: Path) -> None:
    edit(run_dir, 0, only_hits("TIMEOUT"))  # the master answered the poll n4 never did
    _, result = run_checker(run_dir)
    assert "faults" in failed(result), result


def test_unit_4_dropped_from_the_master_fails_faults(run_dir: Path) -> None:
    """The F2 window is read from the master's unit-4 requests, not guessed from a rate."""
    edit(run_dir, 0, without("hex=0404"))
    _, result = run_checker(run_dir)
    assert "faults" in failed(result), result


def test_late_first_answer_after_f2_fails_faults(run_dir: Path) -> None:
    edit(run_dir, 0, lambda lines: [line.replace("M t=12018438", "M t=12148438") for line in lines])
    _, result = run_checker(run_dir)
    assert "faults" in failed(result), result


def test_missing_busy_reply_fails_faults(run_dir: Path) -> None:
    edit(run_dir, 5, lambda lines: [line.replace("hex=0286060000", "hex=0244020400") for line in lines])
    _, result = run_checker(run_dir)
    assert "faults" in failed(result), result


def test_missing_split_fails_violations(run_dir: Path) -> None:
    """The 22 s stall is gone: n3 discards the read silently and the monitor sees a whole one."""
    edit(run_dir, 3, lambda lines: [line.replace("GAP_SPLIT", "GAP_SOMETHING") for line in lines])
    edit(run_dir, 5, lambda lines: [line.replace("st=SPLIT gap=53000 hex=0304000", "st=OK gap=53000 hex=0304000")
                                    for line in lines])
    _, result = run_checker(run_dir)
    assert failed(result) == {"violations"}










def test_retired_violation_line_fails_violations(run_dir: Path) -> None:
    """The field node logs no GAP_VIOLATION any more; a leftover one is reported."""
    edit(run_dir, 3, lambda lines: lines + ["N3 GAP_VIOLATION t=23500000 gap=900000"])
    _, result = run_checker(run_dir)
    assert failed(result) == {"violations"}




def test_tight_event_that_did_not_merge_fails_violations(run_dir: Path) -> None:
    """Without its SPLIT the 21 s event would be two whole frames, one of them (the unit-9
    read) answered by nobody: the TIMEOUT alone is not the event."""
    edit(run_dir, 5, lambda lines: [line.replace("st=SPLIT", "st=OK") if "hex=0904" in line else line
                                    for line in lines])
    _, result = run_checker(run_dir)
    assert failed(result) == {"violations"}


def test_split_away_from_the_events_fails_violations(run_dir: Path) -> None:
    """A third broken frame at 19.6 s: a request that went out too early."""
    edit(run_dir, 5, lambda lines: lines + ["N5 FRAME t=19600000 len=8 st=SPLIT gap=53000 "
                                            "hex=0304000000013028"])
    _, result = run_checker(run_dir)
    assert failed(result) == {"violations"}




def test_overflow_frame_fails_violations(run_dir: Path) -> None:
    edit(run_dir, 5, lambda lines: [line.replace("st=OK gap=5861416 hex=0106000000960000", "st=OVF gap=5861416 "
                                                 "hex=010406000000fa") for line in lines])
    _, result = run_checker(run_dir)
    assert failed(result) == {"violations"}


def test_reply_far_late_fails(run_dir: Path) -> None:
    def delay(lines: list[str]) -> list[str]:
        # the F1 bad-CRC rule: the n2 echo of the 6 s write arrives 100 ms late
        return [line.replace("M t=6000000 SEND", "M t=6110000 SEND") for line in lines]

    edit(run_dir, 0, delay)
    _, result = run_checker(run_dir)
    assert "replies" in failed(result)


def test_missing_log_is_an_error(tmp_path: Path) -> None:
    proc = subprocess.run([sys.executable, str(CHECKER), str(tmp_path)], capture_output=True, text=True)
    assert proc.returncode != 0
    assert "missing" in proc.stderr


def test_plant_record_is_reported(run_dir: Path) -> None:
    _, result = run_checker(run_dir)
    entry = next(entry for entry in result["items"] if entry["name"] == "plant")
    assert entry["ok"]
    assert entry["detail"]["level_mm_at_end"] == 1500
    assert set(entry["detail"]) == {"level_mm_at_end", "pump_starts", "overflow"}

def test_reference_smoke_passes() -> None:
    """The logs of a real smoke of this tree (cz-aql5d-smoke2) pass every item."""
    code, result = run_checker(Path(__file__).resolve().parent / "smoke_ref")
    assert code == 0, [entry for entry in result["items"] if not entry["ok"]]
    violations = next(entry for entry in result["items"] if entry["name"] == "violations")
    assert len(violations["detail"]["splits_s"]) == 2
