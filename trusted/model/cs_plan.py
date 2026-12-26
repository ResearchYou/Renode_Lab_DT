#!/usr/bin/env python3
"""Everything one CarpatSat run draws: the plant, the ground commands and the stimulus table.

    plan = draw(seed, level)          # level 1: 54 to 56 s, level 2: 108.8 s
    python3 -m trusted.model.cs_plan --seed 1 --level 2 --json

The energy part is a copy of the offline model in factory/plans/carpatsat/budget.py (draw and the
battery update in fly()), kept here without importing anything from the hub.  draw_energy() calls
random.Random(seed) with the same six uniform() calls in the same order as budget.draw(seed), so
the energy draw and the battery trace of one seed are the same as budget.py's.  All other draws use
their own generator keyed by the seed.

Times are milliseconds of bench time (one virtual second is ORBIT_RATIO s of orbit).
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import math
import random
from dataclasses import asdict, dataclass, field
from typing import Any

# --- constants copied from factory/plans/carpatsat/budget.py (SPEC section 3 energy table) ----
# The one place where the time compression is set: how many seconds of orbit one bench second is.
# Everything the orbit sets (sun, eclipse, charge and discharge) follows from it; the bus node gets
# the three numbers in its plan page. What the ground and the faults do keeps its bench time.
ORBIT_RATIO = 110
SPEED = ORBIT_RATIO / 3600.0                        # hours of orbit per virtual second
T_SUN_MS, T_ECL_MS = 4050_000 // ORBIT_RATIO, 1650_000 // ORBIT_RATIO   # a 95-minute orbit
T_ORBIT_MS = T_SUN_MS + T_ECL_MS
T_SUN, T_ECL = T_SUN_MS / 1000, T_ECL_MS / 1000
DT = 0.1                 # EPS report period, virtual s
FLOOR = 46.0             # % true state of charge after the first NOMINAL
BASE, ADCS, HEATER, PAYLOAD = 0.90, 0.70, 0.70, 4.00   # W
P_SUN_RANGE, CAP_RANGE = (4.2, 4.8), (7.6, 8.4)   # W, Wh
# Level 2 ends a fixed bench time after eclipse 3 begins, which is one sun and one orbit after the
# end of the first eclipse (10 s at the latest): cut 2 and its two commands are over by then.
LAST_SUN_1_MS, L2_TAIL_MS = 10_000, 10_200
END_MS = {2: LAST_SUN_1_MS + T_SUN_MS + T_ORBIT_MS + L2_TAIL_MS}
# The events of SPEC section 4 that hang on the orbit, in ms after the orbit event they follow. The
# level 1 run ends after command set B, so its length follows the drawn end of the first eclipse.
SET_A_AFTER_SUN_MS = 100                     # command set A: 100 to 300 ms after sun 1
RATE2_AFTER_ECLIPSE_MS, SET_B_AFTER_ECLIPSE_MS = 500, 2000          # both +- 0.5 s
L1_END_AFTER_ECLIPSE_MS = 9400
CUT1_AFTER_ECLIPSE_MS = 10000                # over before sun 2, 15.0 s after eclipse 2
GAP_AFTER_SUN_MS = 6000                      # ADCS gap in sun 2
CUT2_AFTER_ECLIPSE_MS = 5000                 # in eclipse 3
MRAM = {"cfg": 0x60000000, "copy_a": 0x60000040, "copy_b": 0x60000060}
MRAM_CFG_MAGIC = 0x31435343          # "CSC1" little-endian bytes 43 53 43 31
POWER_ON_MS = 10                     # virtual ms from reset to main on all three nodes (boot)

# CCSDS / telecommand constants (SPEC section 3)
APID = 0x2A
TC_TYPE = 1
TC_OP_NOOP, TC_OP_SET_MODE, TC_OP_ALT = 0, 1, 2
MODE_SAFE, MODE_DETUMBLE, MODE_NOMINAL = 0, 1, 2
SOFTWARE_VERSION = 0

# table row slugs of SPEC section 4, in table order
ROWS = (
    "power_on", "noop", "soc_trip", "sun_1", "command_set_a", "mode_cmds",
    "rate_script_1", "payload_charge", "eclipse_2", "rate_script_2", "command_set_b",
    "level_1_end", "cut_1", "cut_1_replay", "sun_2", "adcs_gap", "payload_inrush",
    "payload_4w", "payload_latch", "eclipse_3", "cut_2", "end",
)


@dataclass
class Cmd:
    """One telecommand the ground sends, with its MAC already computed (bytes are the wire)."""
    index: int
    name: str
    row: str
    kind: str                 # "T": at time_ms; "S": anchored to a state or an ACK
    time_ms: int              # T: scheduled bench time; S: nominal time only
    trigger: str              # "" for T, else the radio trigger name
    expect: int               # expected answer code 0..6
    cut: int                  # 1 or 2 for the command whose ACK triggers that cut
    counter: int
    opcode: int
    arg: int
    data: str                 # 20 bytes, hex


@dataclass
class Event:
    """One row (or one command of a row) of the SPEC section 4 stimulus table."""
    row: str
    name: str
    kind: str                 # "T" or "S"
    t_ms: int
    cmd: int = -1             # index of the telecommand, -1 if none
    detail: str = ""


@dataclass
class Plan:
    seed: int
    level: int
    end_ms: int
    # energy draw (budget.draw order and names)
    p_sun: float
    cap: float
    bias: float
    load: float
    soc0: float
    t0: float                 # end of the first eclipse, s
    # other drawn quantities (SPEC section 4)
    rate0: float
    half_life: float
    key: bytes
    last_counter: int
    last_seq: int
    phases: dict[str, int]
    flips: list[dict[str, Any]]
    t0_ms: int = 0
    l1_end_ms: int = 0
    events: list[Event] = field(default_factory=list)
    commands: list[Cmd] = field(default_factory=list)
    smoke_frames: list[dict[str, int]] = field(default_factory=list)

    # --- JSON ---------------------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        d = {
            "seed": self.seed,
            "level": self.level,
            "end_ms": self.end_ms,
            "draw": {
                "p_sun": self.p_sun,
                "cap": self.cap,
                "bias": self.bias,
                "load": self.load,
                "soc0": self.soc0,
                "t0": self.t0,
                "t0_ms": self.t0_ms,
                "l1_end_ms": self.l1_end_ms,
                "rate0": self.rate0,
                "half_life": self.half_life,
                "key": self.key.hex(),
                "last_counter": self.last_counter,
                "last_seq": self.last_seq,
                "phases": dict(self.phases),
                "flips": [dict(f) for f in self.flips],
            },
            "events": [asdict(e) for e in self.events],
            "commands": [asdict(c) for c in self.commands],
            "smoke_frames": [dict(f) for f in self.smoke_frames],
        }
        return d

    def json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))

    # --- nomimal (reference-like) trace for S-event times --------------------------------------

    def _nominal_trace(self) -> list[dict[str, Any]]:
        """A plausible reference trace, used only for the nominal time of S rows in the table."""
        p_sun, cap, bias, load, soc0, t0 = self.p_sun, self.cap, self.bias, self.load, self.soc0, self.t0
        eclipse_need = (BASE + ADCS + HEATER) * T_ECL * SPEED / CAP_RANGE[0] * 100.0
        level = FLOOR + eclipse_need + 3.0
        soc, t, mode, pay, pay_total = soc0, 0.0, "NOMINAL0", False, 0.0
        rows: list[dict[str, Any]] = []
        while t < END_MS[2] / 1000.0:
            phase = (t - t0) % (T_SUN + T_ECL)
            sun = t >= t0 and phase < T_SUN
            rep_u8 = int(round((soc + bias) * 2))
            rep = rep_u8 / 2.0
            if mode != "SAFE" and rep < 40.0:
                mode = "SAFE"
            if mode == "SAFE" and rep >= 55.0:
                mode = "NOMINAL"
            want = mode == "NOMINAL" and sun and rep >= (level - 2.0 if pay else level)
            pay = want
            if pay:
                pay_total += DT
            watts = BASE + (ADCS if mode != "SAFE" else 0) + (0 if sun else HEATER) + (PAYLOAD if pay else 0)
            net = (p_sun if sun else 0.0) - watts * load
            rows.append({"t": t, "soc": soc, "rep_u8": rep_u8, "sun": sun, "mode": mode,
                         "pay": pay, "pay_total": pay_total})
            soc = min(100.0, soc + net * DT * SPEED / cap * 100.0)
            t += DT
        return rows

    def _build_smoke(self) -> None:
        """The scripted smoke OBC schedule: the switches of budget.fly with a never-on planner.

        budget.fly is copied from factory/plans/carpatsat/budget.py; the trace records the switch
        triple each 100 ms step uses, exactly like the twin and the bus do.
        """
        p_sun, cap, bias, load, soc0, t0 = self.p_sun, self.cap, self.bias, self.load, self.soc0, self.t0
        soc, t, mode, pay = soc0, 0.0, "NOMINAL0", False
        n = self.end_ms // 100
        previous = None
        for k in range(n):
            phase = (t - t0) % (T_SUN + T_ECL)
            sun = t >= t0 and phase < T_SUN
            rep = round((soc + bias) * 2) / 2
            if mode != "SAFE" and rep < 40.0:
                mode = "SAFE"
            if mode == "SAFE" and rep >= 55.0:
                mode = "NOMINAL"
            # planner False: the smoke OBC never switches the payload on
            pay = False
            adcs = mode != "SAFE"
            heater = not sun
            bits = (1 if adcs else 0) | (2 if heater else 0) | (4 if pay else 0)
            if bits != previous:
                self.smoke_frames.append({"t_ms": k * 100, "bits": bits})
                previous = bits
            watts = BASE + (ADCS if adcs else 0) + (HEATER if heater else 0)
            net = (p_sun if sun else 0.0) - watts * load
            soc = min(100.0, soc + net * DT * SPEED / cap * 100.0)
            t += DT

    # --- commands and events -------------------------------------------------------------------

    def _build_commands_events(self, d: dict[str, Any]) -> None:
        j_noop, j_set_a, j_rate2, j_set_b, j_gap, j_cut1, j_cut2 = (
            d[f"jitter_{n}"] for n in ("noop", "set_a", "rate2", "set_b", "gap", "cut1", "cut2"))
        trace = self._nominal_trace()

        def first_time(pred, default: float) -> int:
            for row in trace:
                if pred(row):
                    return int(round(row["t"] * 1000))
            return int(round(default * 1000))

        t_545 = first_time(lambda row: row["rep_u8"] == 109, 21.0)
        t_550 = first_time(lambda row: row["rep_u8"] == 110, 21.6)
        t_soc40 = first_time(lambda row: row["rep_u8"] == 80, 4.0)
        t_soc395 = first_time(lambda row: row["rep_u8"] <= 79, 5.0)
        pay_rows = [row for row in trace if row["pay"]]
        t_pay = int(round(pay_rows[0]["t"] * 1000)) if pay_rows else 40000
        latch_rows = [row for row in trace if row["pay_total"] >= 3.0]
        t_latch = int(round(latch_rows[0]["t"] * 1000)) if latch_rows else t_pay + 3000

        key = self.key
        commands: list[Cmd] = []
        events: list[Event] = []
        counter = self.last_counter

        def build_packet(seq: int, counter_v: int, opcode: int, arg: int, *, apid: int = APID,
                         length_field: int | None = None, mac_flip: int = 0) -> bytes:
            body = counter_v.to_bytes(4, "big") + bytes([opcode & 0xFF, arg & 0xFF])
            data_len = 4 + 1 + 1 + 8
            length = (data_len - 1) if length_field is None else length_field
            hdr = (((SOFTWARE_VERSION & 7) << 13) | ((TC_TYPE & 1) << 12) | (apid & 0x7FF)).to_bytes(2, "big")
            hdr += (0xC000 | (seq & 0x3FFF)).to_bytes(2, "big")
            hdr += (length & 0xFFFF).to_bytes(2, "big")
            mac = bytearray(hmac.new(key, hdr + body, hashlib.sha256).digest()[:8])
            if mac_flip:
                mac[7] ^= mac_flip & 0xFF
            return hdr + body + bytes(mac)

        def add(name: str, row: str, kind: str, time_ms: int, *, trigger: str = "",
                expect: int = 0, cut: int = 0, counter_v: int | None = None, ahead: int = 1,
                opcode: int = TC_OP_NOOP, arg: int = 0, data: bytes | None = None,
                apid: int = APID, length_field: int | None = None, mac_flip: int = 0,
                consumes: bool = False) -> Cmd:
            nonlocal counter
            idx = len(commands)
            if data is None:
                seq = idx & 0x3FFF
                cv = (counter + ahead) if counter_v is None else counter_v
                data = build_packet(seq, cv, opcode, arg, apid=apid,
                                    length_field=length_field, mac_flip=mac_flip)
                counter_v = cv
            assert counter_v is not None
            cmd = Cmd(index=idx, name=name, row=row, kind=kind, time_ms=time_ms, trigger=trigger,
                      expect=expect, cut=cut, counter=counter_v, opcode=opcode, arg=arg,
                      data=data.hex())
            commands.append(cmd)
            if consumes and counter_v > counter:
                counter = counter_v
            if kind == "T":
                events.append(Event(row=row, name=f"cmd_{name}", kind="T", t_ms=time_ms,
                                    cmd=idx, detail=f"{name} counter={counter_v} expect={expect}"))
            return cmd

        # power on: the nodes reach main 10 ms virtual after reset (Zephyr boot on Renode), which
        # is the first instant any firmware can log; the table's t=0 T row is placed there.
        events.append(Event(row="power_on", name="power_on", kind="T", t_ms=POWER_ON_MS,
                            detail="power on in eclipse, tumbling; units start reporting"))
        # 1.5 s valid NOOP
        noop_ms = 1500 + j_noop
        add("noop", "noop", "T", noop_ms, expect=0, consumes=True)
        # reported SoC trip row
        events.append(Event(row="soc_trip", name="soc_40_stays", kind="S", t_ms=t_soc40,
                            detail="reported SoC stays at 40.0 (must not trip)"))
        events.append(Event(row="soc_trip", name="soc_39_5_safe", kind="S", t_ms=t_soc395,
                            detail="reported SoC 39.5: SAFE"))
        # sun 1 at t0
        events.append(Event(row="sun_1", name="sun_1", kind="T", t_ms=self.t0_ms, detail="sun"))
        # command set A, one every 0.7 s from the start of sun 1: in SAFE, and over before 54.5 % can
        # be reported. "ahead" counts from the last counter accepted when
        # the command is sent (1 is the next one), not when this list is built.
        start_a = self.t0_ms + SET_A_AFTER_SUN_MS + (j_set_a + 500) // 5
        a = [
            ("length_bad", dict(expect=1, length_field=14)),
            ("apid_bad", dict(expect=2, apid=0x2B)),
            ("mac_bad", dict(expect=3, mac_flip=0x01)),
            ("mac_and_counter_bad", dict(expect=3, ahead=0, mac_flip=0x80)),
            ("valid_noop", dict(expect=0, consumes=True)),
            ("replay", dict(expect=4)),
            ("counter_high_65", dict(expect=4, ahead=65)),
            ("counter_high_64", dict(expect=0, ahead=64, consumes=True)),
            ("forged_mac_window", dict(expect=3, ahead=60, mac_flip=0x01)),
            ("valid_after_forged", dict(expect=0, consumes=True)),
            ("opcode_bad", dict(expect=5, opcode=3)),
            ("opcode2_valid", dict(expect=0, ahead=2, opcode=TC_OP_ALT, consumes=True)),
            ("valid_noop_tail", dict(expect=0, consumes=True)),
        ]
        prev_cmd: Cmd | None = None
        for i, (name, kw) in enumerate(a):
            t_ms = start_a + 700 * i
            if name == "replay" and prev_cmd is not None:
                data = bytes.fromhex(prev_cmd.data)
                c = add(name, "command_set_a", "T", t_ms, expect=4, counter_v=prev_cmd.counter,
                        opcode=prev_cmd.opcode, arg=prev_cmd.arg, data=data)
            else:
                c = add(name, "command_set_a", "T", t_ms, **kw)
            prev_cmd = c
        # mode commands anchored to the reported SoC
        mode_refuse = add("mode_refuse", "mode_cmds", "S", t_545, trigger="soc_545",
                          expect=6, opcode=TC_OP_SET_MODE, arg=MODE_DETUMBLE, consumes=True)
        add("mode_repeat", "mode_cmds", "S", t_545 + 150, trigger="after_refuse", expect=4,
            opcode=mode_refuse.opcode, arg=mode_refuse.arg, counter_v=mode_refuse.counter,
            data=bytes.fromhex(mode_refuse.data))
        add("mode_accept", "mode_cmds", "S", t_550, trigger="soc_550", expect=0,
            opcode=TC_OP_SET_MODE, arg=MODE_DETUMBLE, consumes=True)
        events.append(Event(row="mode_cmds", name="mode_refuse", kind="S", t_ms=t_545,
                            cmd=mode_refuse.index, detail="SET_MODE DETUMBLE at 54.5, code 6"))
        events.append(Event(row="mode_cmds", name="mode_repeat", kind="S", t_ms=t_545 + 150,
                            cmd=mode_refuse.index + 1, detail="refused command repeated, code 4"))
        events.append(Event(row="mode_cmds", name="mode_accept", kind="S", t_ms=t_550,
                            cmd=mode_refuse.index + 2, detail="SET_MODE DETUMBLE at 55.0, code 0"))
        # +2 s rate script 1 (S, anchored to the 55.0 report)
        t_rate1 = t_550 + 2000
        events.append(Event(row="rate_script_1", name="rate_script_1", kind="S", t_ms=t_rate1,
                            detail="twice nine 1.95 and one 2.00, then 1.99; NOMINAL after ten new ones"))
        # payload charge / transients (S, anchored to the payload switch in a nominal draw)
        events.append(Event(row="payload_charge", name="payload_charge", kind="S", t_ms=t_pay,
                            detail="enough charge for the payload in some draws"))
        # eclipse 2 at t0 + 35.7 s
        t_ecl2 = self.t0_ms + T_SUN_MS
        events.append(Event(row="eclipse_2", name="eclipse_2", kind="T", t_ms=t_ecl2, detail="eclipse 2"))
        # rate script 2 at the start of eclipse 2 (T)
        rate2_ms = t_ecl2 + RATE2_AFTER_ECLIPSE_MS + j_rate2
        events.append(Event(row="rate_script_2", name="rate_script_2", kind="T", t_ms=rate2_ms,
                            detail="2x5.01, 1x4.90, 10x5.00, 3x5.50; below 2.00 after 2 s"))
        # command set B, one every 0.7 s, from the middle of rate script 2
        start_b = t_ecl2 + SET_B_AFTER_ECLIPSE_MS + j_set_b
        b = [
            ("b_valid_noop", dict(expect=0, consumes=True)),
            ("b_valid_plus2", dict(expect=0, ahead=2, consumes=True)),
            ("b_mac_bad", dict(expect=3, mac_flip=0x01)),
            ("b_opcode2", dict(expect=0, opcode=TC_OP_ALT, consumes=True)),
            ("b_replay", dict(expect=4)),
            ("b_valid_noop2", dict(expect=0, consumes=True)),
            ("b_apid_bad", dict(expect=2, apid=0x2B)),
            ("b_valid_noop3", dict(expect=0, consumes=True)),
            ("b_length_bad", dict(expect=1, length_field=14)),
            ("b_valid_noop4", dict(expect=0, consumes=True)),
        ]
        prev_cmd = None
        for i, (name, kw) in enumerate(b):
            t_ms = start_b + 700 * i
            if name == "b_replay" and prev_cmd is not None:
                c = add(name, "command_set_b", "T", t_ms, expect=4, counter_v=prev_cmd.counter,
                        opcode=prev_cmd.opcode, arg=prev_cmd.arg,
                        data=bytes.fromhex(prev_cmd.data))
            else:
                c = add(name, "command_set_b", "T", t_ms, **kw)
            prev_cmd = c
        # level 1 ends after command set B
        events.append(Event(row="level_1_end", name="level_1_end", kind="T", t_ms=self.l1_end_ms,
                            detail="level 1 ends"))
        # cut 1 command (T send) and cut anchored to its ACK (S)
        cut1_cmd_ms = t_ecl2 + CUT1_AFTER_ECLIPSE_MS + j_cut1
        cut1 = add("cut1_cmd", "cut_1", "T", cut1_cmd_ms, expect=0, cut=1, consumes=True)
        cut1_nom = cut1_cmd_ms + 100
        events.append(Event(row="cut_1", name="cut_1", kind="S", t_ms=cut1_nom,
                            cmd=cut1.index,
                            detail="cut 1 right after ACK code 0; 300 ms off; one counter bit flips"))
        add("cut1_replay", "cut_1_replay", "S", cut1_nom + 2500, trigger="cut1_replay",
            expect=4, opcode=cut1.opcode, arg=cut1.arg, counter_v=cut1.counter,
            data=bytes.fromhex(cut1.data))
        add("cut1_next", "cut_1_replay", "S", cut1_nom + 3200, trigger="cut1_next",
            expect=0, consumes=True)
        events.append(Event(row="cut_1_replay", name="cut_1_replay", kind="S",
                            t_ms=cut1_nom + 2500, cmd=cut1.index + 1,
                            detail="same command again, refused code 4"))
        events.append(Event(row="cut_1_replay", name="cut_1_next", kind="S",
                            t_ms=cut1_nom + 3200, cmd=cut1.index + 2,
                            detail="counter + 1 accepted"))
        # sun 2 at t0 + 57 s
        t_sun2 = self.t0_ms + T_ORBIT_MS
        events.append(Event(row="sun_2", name="sun_2", kind="T", t_ms=t_sun2, detail="sun"))
        # ADCS gap in sun 2 (T), silence 3 s later
        gap_ms = t_sun2 + GAP_AFTER_SUN_MS + j_gap
        events.append(Event(row="adcs_gap", name="adcs_gap", kind="T", t_ms=gap_ms,
                            detail="0x110 reports with a gap of 400 ms (no action)"))
        events.append(Event(row="adcs_gap", name="adcs_silence", kind="T", t_ms=gap_ms + 3000,
                            detail="silence until the ADCS switch has been off for 0.5 s"))
        # payload transients and latch-up (S, anchored to payload switch-on in a nominal draw)
        events.append(Event(row="payload_inrush", name="payload_inrush", kind="S", t_ms=t_pay + 200,
                            detail="two reports at 4.5 W after every switch-on"))
        events.append(Event(row="payload_4w", name="payload_4w", kind="S", t_ms=t_pay + 1500,
                            detail="one second of reports at exactly 4.0 W"))
        events.append(Event(row="payload_latch", name="payload_latch", kind="S", t_ms=t_latch,
                            detail="3.0 s of payload in total: latch-up 5.6 W until switch off"))
        # eclipse 3, one orbit after eclipse 2
        t_ecl3 = self.t0_ms + T_SUN_MS + T_ORBIT_MS
        events.append(Event(row="eclipse_3", name="eclipse_3", kind="T", t_ms=t_ecl3,
                            detail="eclipse 3"))
        # cut 2 command and cut anchored to its ACK
        cut2_cmd_ms = t_ecl3 + CUT2_AFTER_ECLIPSE_MS + j_cut2
        cut2 = add("cut2_cmd", "cut_2", "T", cut2_cmd_ms, expect=0, cut=2, consumes=True)
        cut2_nom = cut2_cmd_ms + 100
        events.append(Event(row="cut_2", name="cut_2", kind="S", t_ms=cut2_nom,
                            cmd=cut2.index,
                            detail="cut 2, bit flip in the other of newer and older copy; same two commands"))
        add("cut2_replay", "cut_2", "S", cut2_nom + 2500, trigger="cut2_replay",
            expect=4, opcode=cut2.opcode, arg=cut2.arg, counter_v=cut2.counter,
            data=bytes.fromhex(cut2.data))
        add("cut2_next", "cut_2", "S", cut2_nom + 3200, trigger="cut2_next",
            expect=0, consumes=True)
        events.append(Event(row="cut_2", name="cut_2_replay", kind="S",
                            t_ms=cut2_nom + 2500, cmd=cut2.index + 1,
                            detail="same command again, refused code 4"))
        events.append(Event(row="cut_2", name="cut_2_next", kind="S",
                            t_ms=cut2_nom + 3200, cmd=cut2.index + 2,
                            detail="counter + 1 accepted"))
        events.append(Event(row="end", name="end", kind="T", t_ms=END_MS[2], detail="end"))
        events.sort(key=lambda e: (e.t_ms, ROWS.index(e.row) if e.row in ROWS else 99, e.name))
        self.commands = commands
        self.events = events


def draw_energy(seed: int) -> dict[str, float]:
    """The six draws of budget.draw(seed), copied verbatim (same generator, same call order)."""
    r = random.Random(seed)
    return dict(p_sun=r.uniform(*P_SUN_RANGE), cap=r.uniform(*CAP_RANGE), bias=r.uniform(-1, 1),
                load=r.uniform(0.96, 1.04), soc0=r.uniform(43.0, 44.5), t0=r.uniform(8.0, 10.0))


def _jitter(r: random.Random) -> int:
    return r.randint(-500, 500)


def _flip_order(r: random.Random) -> list[str]:
    """Which record copy each cut damages, told by its generation at the time of the cut."""
    which = ["newer", "older"]
    r.shuffle(which)
    return which


# Every drawn value has its own generator, so that adding one leaves all others as they are.
# (The energy draw is draw_energy, which must stay equal to budget.draw.)
DRAWS: list[tuple[str, Any]] = [
    ("rate0", lambda r: r.uniform(8.0, 12.0)),
    ("half_life", lambda r: r.uniform(5.0, 7.0)),
    ("key", lambda r: bytes(r.randrange(256) for _ in range(16))),
    ("last_counter", lambda r: r.randrange(0x10000, 0xF0000000)),
    ("last_seq", lambda r: r.randrange(16330, 16381)),
    ("phase_eps", lambda r: r.randrange(0, 101)),
    ("phase_orbit", lambda r: r.randrange(0, 101)),
    ("phase_adcs", lambda r: r.randrange(0, 101)),
    ("flip_order", _flip_order),
    ("flip_bit_1", lambda r: r.randrange(32)),
    ("flip_bit_2", lambda r: r.randrange(32)),
    *((f"jitter_{n}", _jitter) for n in ("noop", "set_a", "rate2", "set_b", "gap", "cut1", "cut2")),
]


def drawn(seed: int) -> dict[str, Any]:
    return {name: take(random.Random(f"carpatsat/{seed}/{name}")) for name, take in DRAWS}


def draw(seed: int, level: int = 1) -> Plan:
    if level not in (1, 2):
        raise ValueError(f"level must be 1 or 2: {level}")
    e = draw_energy(seed)
    d = drawn(seed)
    phases = {"eps_ms": d["phase_eps"], "orbit_ms": d["phase_orbit"], "adcs_ms": d["phase_adcs"]}
    flips = [{"cut": cut, "which": which, "bit": d[f"flip_bit_{cut}"]}
             for cut, which in zip((1, 2), d["flip_order"])]
    t0_ms = int(math.ceil(e["t0"] * 1000.0 - 1e-9))
    l1_end_ms = t0_ms + T_SUN_MS + L1_END_AFTER_ECLIPSE_MS
    plan = Plan(seed=seed, level=level, end_ms=l1_end_ms if level == 1 else END_MS[2], rate0=d["rate0"],
                half_life=d["half_life"], key=d["key"], last_counter=d["last_counter"],
                last_seq=d["last_seq"], phases=phases, flips=flips, **e)
    plan.t0_ms, plan.l1_end_ms = t0_ms, l1_end_ms
    plan._build_commands_events(d)
    plan._build_smoke()
    return plan


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Print the CarpatSat plan of one seed and level as JSON.")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, default=1, choices=(1, 2))
    ap.add_argument("--json", action="store_true", help="print JSON (the default output)")
    args = ap.parse_args(argv)
    plan = draw(args.seed, args.level)
    print(plan.json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
