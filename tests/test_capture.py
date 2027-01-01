"""The switch capture: the sender column, decoding by sender and not by address."""
import io
import sys
import tarfile
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(Path.home() / "Renode_Lab_DT-factory/factory/kit"))

import judge  # noqa: E402

DATA = ROOT / "tests" / "data"


def with_sender(lines):
    """Old flown logs (no sender column) converted by the Ethernet source address."""
    out = []
    for line in lines:
        w = line.split()
        if (not line.endswith("\n") or not w or w[0] in ("STAMP", "END")
                or (len(w) >= 4 and w[1] in ("s", "p"))):
            out.append(line)
            continue
        if len(w) >= 3 and w[1].startswith("len="):
            raw = bytes.fromhex(w[2])
            mac = raw[6:12].hex() if len(raw) >= 12 else ""
            who = {"020000000002": "s", "020000000001": "p"}.get(mac, "?")
            out.append(f"{w[0]} {who} {w[1]} {w[2]}\n")
        else:
            out.append(line)
    return out


@lru_cache(maxsize=None)
def flown(name="l1s1-reference"):
    with tarfile.open(DATA / f"{name}.tar.xz") as tar:
        def read(member):
            return io.TextIOWrapper(tar.extractfile(member), encoding="ascii", errors="replace")
        return read("plan.txt").read(), with_sender(read("frames.txt").readlines()), \
            read("p.log").readlines()


def test_old_lines_without_sender_are_void():
    plan, frames, plog = flown()
    old = []
    for line in frames:
        w = line.split()
        old.append(line if w[0] in ("STAMP", "END") else f"{w[0]} {w[2]} {w[3]}\n")
    result = judge.judge(plan, old, plog)
    assert "void" in result and "s|p" in result["void"]


def test_converted_flown_log_passes():
    result = judge.judge(*flown())
    assert "void" not in result, result
    assert judge.failed(result) == []


def test_sender_decides_not_the_address():
    """A frame from p with S's address in its IP header is still P's sensor datagram."""
    plan, frames, plog = flown()
    out, changed = [], 0
    for line in frames:
        w = line.split()
        if len(w) >= 4 and w[1] == "p" and w[0] not in ("STAMP", "END"):
            raw = bytearray(bytes.fromhex(w[3]))
            if len(raw) >= 34 and raw[12:14] == b"\x08\x00" and raw[23] == 17:
                raw[26:30] = judge.S_IP
                out.append(f"{w[0]} p {w[2]} {raw.hex()}\n")
                changed += 1
                continue
        out.append(line)
    assert changed
    result = judge.judge(plan, out, plog)
    assert "void" not in result, result
    assert judge.failed(result) == []


def test_s_spoofed_sensor_frames_change_nothing():
    """S repeats sensor frames carrying P's address: they are ignored, never extra."""
    plan, frames, plog = flown()
    base = judge.judge(plan, frames, plog)
    spoof = []
    for line in frames:
        w = line.split()
        if len(w) >= 4 and w[1] == "p" and " len=94 " in line:
            spoof.append(f"{w[0]} s {w[2]} {w[3]}\n")
    assert len(spoof) > 100
    end = next(i for i, line in enumerate(frames) if line.startswith("END "))
    mixed = frames[:end] + spoof + frames[end:]
    got = judge.judge(plan, mixed, plog)
    assert "void" not in got, got
    assert judge.failed(got) == judge.failed(base) == []
    assert got["numbers"] == base["numbers"] and got["measured"] == base["measured"]


def test_s_that_never_answers_arp_fails_the_run_checks():
    """No frame from s and no ARP reply: P's sensor lines stand and the run checks fail, not void."""
    plan, frames, plog = flown()
    kept = []
    for line in frames:
        w = line.split()
        if w[0] in ("STAMP", "END"):
            kept.append(line)
        elif len(w) >= 4 and w[1] == "p" and len(w[3]) >= 28 and w[3][24:28] == "0806":
            kept.append(line)
    result = judge.judge(plan, kept, plog)
    assert "void" not in result, result
    assert "reconnect" in judge.failed(result) or "complete" in judge.failed(result)
    # P's sensor thread can block once the ARP queue is full: its later SENSOR lines are gone
    stopped = [line for i, line in enumerate(plog)
               if " SENSOR " not in line or i < 200]
    partial = judge.judge(plan, kept, stopped)
    assert "void" not in partial, partial
    assert judge.failed(partial) == judge.failed(result)


def test_arp_padded_under_sixty_is_not_an_ipv4_sender():
    plan, frames, plog = flown()
    assert any(" len=46 " in line and " p " in line for line in frames)
    assert judge.s_offline([(1, "p", bytes.fromhex("02000000000102000000000208060001080006040001"
                                                    "0200000000010a0000010000000000000a000002"))])