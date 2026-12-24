"""n7's log of a run in which every station does what the statement asks, line by line, with
hooks to break one thing. The numbers (first byte 2.4 ms into the slot, clock 250 us late) are
those of the reference's recorded runs."""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))

import check_core as cc  # noqa: E402

SF = cc.SUPERFRAME_US
FIRST_BYTE_US = 2_400
P_S = {1: 36.0, 2: 36.5, 3: 37.0, 4: 37.2, 5: 37.4, 6: 35.7}


def make_truth(**kw: Any) -> cc.Truth:
    base: dict[str, Any] = dict(origin_ms=20_000, p_s=dict(P_S), f6=True, dead=5,
                                f5_first_sf=91, f5_skips=40)
    return cc.Truth(**{**base, **kw})


def boot(t: cc.Truth) -> str:
    flags = 0x80000000 | t.f4 | t.f5 << 1 | t.f6 << 2 | t.f5_skips << 8
    first = t.f5_sfs[0] if t.f5 else 0
    return (f"N7 boot role=0x514e0007 origin_ms={t.origin_ms} f5_origin_ms={first * 200 - 3000} "
            f"flags=0x{flags:x}")


def beacon(sf: int, ack: int = 0) -> str:
    return (f"N7 t={sf * SF} tx type=BEACON src=0 seq={sf & 0xFF} len=14 crc=ok slot=0 "
            f"off_us=0 air_us=14588 ack=0x{ack:02x} sf={sf}")


def frame(kind: str, k: int, t_us: int, seq: int, tail: str, length: int, crc: str = "ok") -> str:
    ph = t_us % SF
    slot, off = ("guard", ph - 180_000) if ph >= 180_000 else (str(ph // 20_000), ph % 20_000)
    return (f"N7 t={t_us} rx type={kind} src={k} seq={seq} len={length} crc={crc} slot={slot} "
            f"off_us={off} air_us={length * 1042}{tail}")


def hb(k: int, t_us: int, *, err: int = -250, status: int = 3, rms: int = 1000,
       seq: int = 0, crc: str = "ok") -> str:
    return frame("HEARTBEAT", k, t_us, seq,
                 f" hb_t={t_us + err} status=0x{status:02x} rms_ug={rms}", 14, crc)


def pick(k: int, t_us: int, pick_t_us: int, *, seq: int | None = None, crc: str = "ok") -> str:
    return frame("PICK", k, t_us, k if seq is None else seq,
                 f" pick_t_us={pick_t_us} peak_ug10=0", 13, crc)


def slot_t(k: int, sf: int, off: int = FIRST_BYTE_US) -> int:
    return sf * SF + k * 20_000 + off


def pick_sf(t: cc.Truth, k: int) -> int:
    """First superframe whose slot k starts at least 0.8 s after the P arrival."""
    return -(-(round(t.p_s[k] * 1e6) + 800_000 - k * 20_000) // SF)


def good_events(t: cc.Truth, rms: Callable[[int, int], int] | None = None) -> list[tuple[int, str]]:
    """(time, line) of a correct run; ``rms(station, t_us)`` gives the reported noise RMS."""
    out = [(sf * SF, beacon(sf) if sf not in t.f5_sfs else f"N7 t={sf * SF} fault F5 skip sf={sf}")
           for sf in range(t.last_sf + 1)]
    for k in cc.STATIONS:
        for sf in range(10, t.last_sf + 1, 10):
            at = slot_t(k, sf)
            noise = 0 if k == t.dead else (rms(k, at) if rms else 1000)
            out.append((at, hb(k, at, status=2 if k == t.dead else 3, rms=noise, seq=sf // 10)))
        if k == t.dead:
            continue
        reported = round(t.p_s[k] * 1e4 + 200) * 100  # 20 ms late
        sf0 = pick_sf(t, k)
        copies = 4 if t.f6 and k == cc.F6_STATION else 2 if t.f4 and k == cc.F4_STATION else 1
        for i in range(copies):
            at = slot_t(k, sf0 + i)
            collided = t.f4 and k == cc.F4_STATION and i == 0
            if collided:
                out.append((at - 1, f"N7 t={at} fault F4 slot=4 reply=noise n=6 bytes=112d5c2a1de5"))
            out.append((at, pick(k, at, reported, crc="bad" if collided else "ok")))
            if t.f6 and k == cc.F6_STATION:
                out.append((at + 1, f"N7 t={at} fault F6 nack src=1 seq={k}"))
    return sorted(out, key=lambda e: e[0])


def transmitters(log: list[str]) -> dict[int, bytes]:
    """The bytes each station's transmitter gave out in this log (CRC bytes 0: nobody reads them)."""
    out = dict.fromkeys(cc.STATIONS, b"")
    for f in cc.parse_log_lines(log):
        if f.tx:
            continue
        if f.type == "HEARTBEAT":
            body = f.hb_t.to_bytes(4, "little") + bytes([f.status]) + f.rms_ug.to_bytes(2, "little")
        else:
            body = (f.pick_t_us // 100).to_bytes(4, "little") + f.peak_ug10.to_bytes(2, "little")
        out[f.src] += bytes([cc.FRAME_SYNC, len(body) + 3, cc.STATION_TYPES[f.type], f.src,
                             f.seq]) + body + bytes(2)
    return out


def write_transmitters(log: list[str], run_dir: Path) -> None:
    for k, tx in transmitters(log).items():
        (run_dir / f"n{k}.radio").write_bytes(tx)


def lines(t: cc.Truth, events: list[tuple[int, str]] | None = None) -> list[str]:
    return ["*** Booting Zephyr OS build v4.4.1 ***", boot(t)] + [
        line for _t, line in (good_events(t) if events is None else events)]
