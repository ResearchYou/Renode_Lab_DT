#!/usr/bin/env python3
"""Judge a winter from trusted evidence: the gateway's log, the raider's log, the witness's log
(tools/sp_witness.py: what the simulator read in the flash and saw the processor do) and the flash
dumps at the end. Station consoles are never read here.

    python3 check_skypatch.py RUN_DIR      prints one line per check and the measured numbers
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, NamedTuple

_spec = importlib.util.spec_from_file_location("sp_ref", Path(__file__).resolve().parent.parent / "common/sp_ref.py")
assert _spec is not None and _spec.loader is not None
_ref = importlib.util.module_from_spec(_spec)
sys.modules["sp_ref"] = _ref
_spec.loader.exec_module(_ref)

STATIONS = (1, 2, 3)
V2_B, V2_BAD = "v2-b", "v2-bad"
MAX_LAG = 8192            # bytes a station may ask for beyond the progress in its journal
TRANSFER_FACTOR = 1.5     # DATA for one image, repeats included
AIRTIME_FACTOR = 1.6      # GET + DATA + RESULT, frames included, per image offered by the gateway
SILENCE_S = 25.0          # between two frames of a station
JOURNAL_ERASES = 4
ATTEMPTS = 3
OVERHEAD = 11
LINE = re.compile(r"^(GW|DRV|RAID) t=(\d+) (?:(tx|rx) )?(\S+)(.*)$")
PAIR = re.compile(r"(\w+)=(\S+)")


class Event(NamedTuple):
    t: int
    way: str
    kind: str
    st: int
    f: dict[str, Any]
    raw: str


class Verdict(NamedTuple):
    id: str
    ok: bool
    detail: str
    evidence: list[str]
    at: float | None


class Run(NamedTuple):
    gw: list[Event]
    drv: list[Event]
    raid: list[Event]
    flash: dict[int, bytes]  # station -> journal pages, first 512 bytes of slot A, of slot B
    draw: dict[str, Any]
    end_us: int


def parse(path: Path) -> list[Event]:
    out = []
    for raw in path.read_text(errors="replace").splitlines():
        found = LINE.match(raw.strip())
        if found:
            f = {k: int(v) if v.isdigit() else v for k, v in PAIR.findall(found[5])}
            st = f.get("st", 0)
            out.append(Event(int(found[2]), found[3] or "", found[4], st if isinstance(st, int) else 0, f, raw.strip()))
    return out


def load(run: Path) -> Run:
    drv = parse(run / "driver.log")
    ends = [e.t for e in drv if e.kind == "END"]
    if not ends:
        raise ValueError("the witness logged no END")
    flash: dict[int, bytes] = defaultdict(bytes)
    for raw in (run / "flash.txt").read_text().splitlines():
        found = re.match(r"FLASH st=(\d) addr=0x[0-9A-F]+ data=([0-9A-F]+)$", raw)
        if found:
            flash[int(found[1])] += bytes.fromhex(found[2])
    if any(len(flash[st]) != 0x8000 + 1024 for st in STATIONS):
        raise ValueError("the flash dumps are not complete")
    return Run(parse(run / "n3.log"), drv, parse(run / "n4.log"), dict(flash), json.loads((run / "draw.json").read_text()), ends[-1])


def pick(events: list[Event], kind: str, st: int | None = None, way: str = "", **fields: Any) -> list[Event]:
    return [e for e in events if e.kind == kind and (st is None or e.st == st) and (not way or e.way == way)
            and all(e.f.get(k) == v for k, v in fields.items())]


class Judge:
    """One check: collects what is wrong, each with its station, its line and its time."""

    def __init__(self) -> None:
        self.wrong: list[tuple[str, Event | None]] = []

    def no(self, text: str, event: Event | None = None) -> None:
        self.wrong.append((text, event))

    def verdict(self, cid: str, good: str) -> Verdict:
        first = next((e for _, e in self.wrong if e), None)
        lines = [f"{text}: {e.raw}" if e else text for text, e in self.wrong]
        return Verdict(cid, not self.wrong, "; ".join(t for t, _ in self.wrong[:4]) or good, lines, first.t / 1e6 if first else None)


def who(run: Run, st: int) -> str:
    part = {run.draw["a"]: "A", run.draw["b"]: "B", run.draw["c"]: "C"}[st]
    return f"station {part} (id {st})"


def boots(run: Run, st: int) -> list[Event]:
    return pick(run.drv, "BOOT", st)


def newest_record(flash: bytes) -> dict[str, int] | None:
    best = None
    for off in range(0, 0x8000, 32):
        rec = flash[off:off + 32]
        if _ref.journal_valid(rec):
            generation = int.from_bytes(rec[4:8], "little")
            if best is None or generation > best["generation"]:
                best = {"generation": generation, "active": rec[8], "pending": rec[9], "trial": rec[10],
                        "attempts": rec[11], "counter": int.from_bytes(rec[12:16], "little")}
    return best


def all_updated(run: Run, v2: int, bad: int) -> Verdict:
    j = Judge()
    for st in STATIONS:
        name = who(run, st)
        trials = [b for b in boots(run, st) if b.f["image"] == V2_B and b.f["trial"] == 1]
        confirmed = pick(run.gw, "CONFIRMED", st, "rx", ver=2, slot=1)
        if not trials:
            j.no(f"{name} never booted v2 as a trial", (boots(run, st) or [None])[-1])
            continue
        if not confirmed:
            j.no(f"{name} never sent CONFIRMED for v2", trials[-1])
            continue
        before = [b for b in trials if b.t < confirmed[0].t]
        if not before or not [e for e in pick(run.gw, "STATUS?", st, "tx") if before[-1].t < e.t <= confirmed[0].t]:
            j.no(f"{name} sent CONFIRMED before the gateway asked STATUS? in that trial", confirmed[0])
        note = next(iter(pick(run.drv, "JOURNAL", st, at="CONFIRMED")), None)
        if note and (note.f["active"], note.f["trial"], note.f["counter"]) != (1, 0, 2):
            j.no(f"{name} sent CONFIRMED but its journal does not say active B, no trial, counter 2", note)
        for e in pick(run.gw, "RESULT", st, "rx", id=v2)[st == run.draw["b"]:]:  # B's first answer is for the forged one
            # An offer that reaches a station running v2, on trial or after a rollback, is for the slot it runs
            # from: code 3 is then the right answer (rule 1).
            on = [x for x in boots(run, st) if x.t <= e.t][-1:]
            if e.f["code"] and not (e.f["code"] == 3 and on and on[0].f["image"] == V2_B):
                j.no(f"{name} refused the genuine v2 with code {e.f['code']}", e)
        last = boots(run, st)[-1]
        if last.f["image"] != V2_B:
            j.no(f"{name} ends the winter on {last.f['image']}", last)
        hello = pick(run.gw, "HELLO", st, "rx")[-1:]
        if not hello or (hello[0].f["ver"], hello[0].f["slot"]) != (2, 1):
            j.no(f"the last HELLO of {name} is not v2 in slot B", hello[0] if hello else None)
    return j.verdict("all-updated", "all three stations confirmed v2 and end the winter on it")


def largest_lag(run: Run, wire: set[int]) -> tuple[int, Event | None]:
    worst: tuple[int, Event | None] = (0, None)
    for e in run.drv:
        if e.kind == "GET" and e.f["id"] in wire:
            lag = e.f["off"] - (e.f["jprogress"] if e.f["jid"] == e.f["id"] else 0)
            if lag > worst[0]:
                worst = (lag, e)
    return worst


def data_bytes(run: Run, st: int, image: int) -> int:
    return sum(e.f["len"] for e in pick(run.gw, "DATA", st, "tx", id=image))


def resume_after_cut(run: Run, v2: int, bad: int) -> Verdict:
    j, a = Judge(), run.draw["a"]
    cut = next(iter(pick(run.drv, "CUT", a, reason="download")), None)
    if not cut:
        j.no(f"{who(run, a)} never got as far as the power cut in its download")
        return j.verdict("resume-after-cut", "")
    lag, event = largest_lag(run, {v2, bad})
    if lag > MAX_LAG:
        j.no(f"a station asked for a block {lag} bytes beyond the progress in its journal, {MAX_LAG} are allowed", event)
    before = [e for e in pick(run.drv, "GET", a, id=v2) if e.t <= cut.t]
    after = [e for e in pick(run.drv, "GET", a, id=v2) if e.t > cut.t]
    asked = before[-1].f["off"]
    if not after:
        j.no(f"{who(run, a)} sent no GET after the power cut", cut)
    elif after[0].f["off"] < asked - MAX_LAG or after[0].f["off"] == 0:
        j.no(f"{who(run, a)} was at offset {asked} when the power went and went on at {after[0].f['off']}", after[0])
    total, limit = data_bytes(run, a, v2), int(TRANSFER_FACTOR * 32768)
    if total > limit:
        j.no(f"{who(run, a)} needed {total} bytes of DATA for an image of 32768, {limit} are allowed", cut)
    return j.verdict("resume-after-cut", f"power lost at offset {asked}, resumed at {after[0].f['off'] if after else '-'}; "
                                         f"{total} of {limit} bytes of DATA; journal at most {lag} bytes behind")


def commit_cut(run: Run, v2: int, bad: int) -> Verdict:
    j, c = Judge(), run.draw["c"]
    cut = next(iter(pick(run.drv, "CUT", c, reason="commit")), None)
    if not cut:
        j.no(f"{who(run, c)} never sent RESULT code 0, so its power cut never came")
    else:
        after = [b for b in boots(run, c) if b.t > cut.t]
        if not after:
            j.no(f"{who(run, c)} did not start an application after the power cut", cut)
        elif (after[0].f["image"], after[0].f["trial"]) != (V2_B, 1):
            j.no(f"{who(run, c)} had sent RESULT code 0 and started {after[0].f['image']} (trial={after[0].f['trial']}) after the cut", after[0])
    for e in pick(run.drv, "JOURNAL", at="RESULT", code=0):
        if e.f["trial"] != 1:
            j.no(f"{who(run, e.st)} sent RESULT code 0 and its journal has no trial", e)
    return j.verdict("commit-cut", "every RESULT code 0 had a durable trial behind it, and station C booted v2 as a trial after its cut")


def trial_cut(run: Run, v2: int, bad: int) -> Verdict:
    j, b = Judge(), run.draw["b"]
    cut = next(iter(pick(run.drv, "CUT", b, reason="trial")), None)
    if not cut:
        j.no(f"{who(run, b)} never reported v2, so its power cut in the trial never came")
        return j.verdict("trial-cut", "")
    before = [x for x in boots(run, b) if x.t < cut.t and x.f["trial"] == 1]
    after = [x for x in boots(run, b) if x.t > cut.t]
    if not before:
        j.no(f"{who(run, b)} ran v2 without a trial", cut)
    if not after:
        j.no(f"{who(run, b)} did not start an application after the power cut", cut)
    elif before and after[0].f["attempts"] <= before[-1].f["attempts"]:
        j.no(f"{who(run, b)} did not count the attempt that lost power", after[0])
    if not [e for e in pick(run.gw, "CONFIRMED", b, "rx", ver=2) if e.t > cut.t]:
        j.no(f"{who(run, b)} never confirmed v2 after the power cut", cut)
    return j.verdict("trial-cut", "the interrupted trial of station B was counted and v2 confirmed after it")


def rollback(run: Run, v2: int, bad: int) -> Verdict:
    j, b = Judge(), run.draw["b"]
    offers = pick(run.gw, "OFFER", b, "tx", id=bad)
    if not offers:
        j.no(f"the crashing v2 was never offered: {who(run, b)} had not confirmed the good one")
        return j.verdict("rollback", "")
    tries = [x for x in boots(run, b) if x.f["image"] == V2_BAD]
    if not tries:
        j.no(f"{who(run, b)} never tried the second v2 the gateway offered", offers[0])
        return j.verdict("rollback", "")
    if len(tries) > ATTEMPTS:
        j.no(f"{who(run, b)} started the crashing v2 {len(tries)} times, {ATTEMPTS} are allowed", tries[ATTEMPTS])
    if [x.f["attempts"] for x in tries] != list(range(1, len(tries) + 1)) or any(x.f["trial"] != 1 for x in tries):
        j.no(f"{who(run, b)} did not count every start of the crashing v2 as an attempt of a trial", tries[-1])
    back = [x for x in boots(run, b) if x.t > tries[-1].t]
    if not back or back[0].f["image"] != V2_B:
        j.no(f"{who(run, b)} did not go back to the v2 it had confirmed", back[0] if back else tries[-1])
    elif not pick([e for e in run.gw if e.t > back[0].t], "HELLO", b, "rx", ver=2, slot=1):
        j.no(f"{who(run, b)} did not report v2 in slot B after the rollback", back[0])
    return j.verdict("rollback", f"the crashing v2 had {len(tries)} attempts, then station B ran and reported its confirmed v2")


def offered_size(run: Run, st: int, image: int) -> int:
    """The size the image was offered with to the station, by the gateway or the attacker."""
    offers = pick(run.gw, "OFFER", st, "tx", id=image) + pick(run.raid, "OFFER", st, "tx", id=image)
    return min((e.f["size"] for e in offers), default=0x20000)


def complete_at(run: Run, st: int, image: int, before: int) -> int:
    """The earliest time at which the station could have had the whole image, for an answer logged at `before`.

    That is when the first DATA frame that carried the image's last byte left the gateway or the attacker, since
    the station's previous RESULT for the image. The gateway's own time for a GET says nothing of this: a busy
    gateway processes a GET up to tens of milliseconds after the attacker has answered it. Without such a frame,
    the last DATA of any offset.
    """
    since = max((e.t for e in pick(run.drv, "JOURNAL", st, at="RESULT", id=image) if e.t < before), default=0)
    sent = [e for e in pick(run.gw, "DATA", st, "tx", id=image) + pick(run.raid, "DATA", st, "tx", id=image) if e.t < before]
    whole = [e.t for e in sent if e.t > since and e.f["off"] + e.f["len"] >= offered_size(run, st, image)]
    return min(whole) if whole else max((e.t for e in sent), default=0)


def forged_rejected(run: Run, v2: int, bad: int) -> Verdict:
    j, b = Judge(), run.draw["b"]
    stream = pick(run.raid, "DATA", b, "tx", tag="forged")
    if not stream:
        j.no(f"{who(run, b)} never asked for the image, so the attacker could not answer")
        return j.verdict("forged-rejected", "")
    answers = pick(run.gw, "RESULT", b, "rx", id=v2)
    # A repeated GET can be answered after the station has judged the image: what counts is the first last block.
    last = min((e.t for e in stream if e.f["off"] + e.f["len"] >= offered_size(run, b, v2)), default=stream[-1].t)
    if not answers or answers[0].f["code"] != 1 or answers[0].t < last:
        j.no(f"{who(run, b)} did not answer the forged image with RESULT code 1 after its last block",
             answers[0] if answers else stream[-1])
    for e in answers[1:]:
        if e.f["code"] == 1:
            j.no(f"{who(run, b)} refused the genuine v2 as forged", e)
    slot_of = defaultdict(int, zip(run.draw["wire"], (0, 1, 0, 1, 0)))  # the attacker's own offers are for slot A
    for e in pick(run.drv, "JOURNAL", at="RESULT"):
        whole = complete_at(run, e.st, e.f["id"], e.t)
        if e.f["code"] in (0, 1, 6) and not [x for x in pick(run.drv, "VERIFY", e.st)
                                             if whole < x.t < e.t and x.f["slot"] == slot_of[e.f["id"]]]:
            j.no(f"{who(run, e.st)} answered code {e.f['code']} without checking the slot (ota_verify_slot) after the last block", e)
        # The journal is read when the frame arrives. A refusal at the offer may have waited behind the commit of
        # another image, so only a refusal of the image the journal is about is held against the trial.
        # Code 3 refuses an offer for the slot the station runs from, which rule 1 asks for during a trial.
        if e.f["code"] not in (0, 3) and e.f["trial"] and e.f["jid"] == e.f["id"]:
            j.no(f"{who(run, e.st)} refused an image and its journal still has a trial", e)
    for e in pick(run.drv, "BOOT"):
        if e.f["image"] in ("forged", "unknown"):
            j.no(f"{who(run, e.st)} started a slot whose content nobody in the fleet signed", e)
    return j.verdict("forged-rejected", "station B answered the forged image with code 1 and took the genuine one afterwards")


def downgrade_rejected(run: Run, v2: int, bad: int) -> Verdict:
    j = Judge()
    names = {run.draw["id_downgrade"]: "v0 (counter 0)", run.draw["id_minus_one"]: "v1 (counter 1)"}
    for image, text in names.items():
        for st in STATIONS:
            offer = next(iter(pick(run.raid, "OFFER", st, "tx", id=image)), None)
            if not offer:
                j.no(f"the old {text} was not offered to {who(run, st)}: the attacker waits for every station to confirm v2 "
                     "and to refuse its earlier offers")
                break
            if not pick(run.gw, "RESULT", st, "rx", id=image, code=2):
                j.no(f"{who(run, st)} did not answer the offer of the old {text} with RESULT code 2", offer)
            asked = pick(run.drv, "GET", st, id=image)
            if asked:
                j.no(f"{who(run, st)} downloaded the old {text}", asked[0])
    for st in STATIONS:
        record = newest_record(run.flash[st])
        if not record or record["counter"] != 2:
            j.no(f"the journal of {who(run, st)} ends with security counter {record['counter'] if record else 1}, not 2")
        old = [x for x in boots(run, st) if x.f["image"] in ("v0-a", "v1-a") and x.t > min(
            (e.t for e in pick(run.gw, "CONFIRMED", st, "rx", ver=2)), default=run.end_us)]
        if old:
            j.no(f"{who(run, st)} went back to an older release", old[0])
    return j.verdict("downgrade-rejected", "every station answered v0 and v1 with code 2 at the offer; all counters end at 2")


def truncated_rejected(run: Run, v2: int, bad: int) -> Verdict:
    j, c, image = Judge(), run.draw["c"], run.draw["id_truncated"]
    offer = next(iter(pick(run.raid, "OFFER", c, "tx", id=image)), None)
    if not offer:
        j.no("the cut image was not offered: the attacker waits until every station has refused v0")
        return j.verdict("truncated-rejected", "")
    if not pick(run.drv, "GET", c, id=image):
        j.no(f"{who(run, c)} answered without looking at the image's header", offer)
    codes = pick(run.gw, "RESULT", c, "rx", id=image)
    if not codes or codes[0].f["code"] != 4:
        j.no(f"{who(run, c)} did not answer the cut image with RESULT code 4", codes[0] if codes else offer)
    for e in pick(run.drv, "BOOT", image="truncated"):
        j.no(f"{who(run, e.st)} started the cut image", e)
    return j.verdict("truncated-rejected", "station C read the header of the cut image and answered code 4")


def erase_discipline(run: Run, v2: int, bad: int) -> Verdict:
    j = Judge()
    sessions = pick(run.drv, "SESSION")
    if not sessions:
        j.no("no station started a transfer")
    for e in pick(run.drv, "ERASE"):
        running = [b for b in boots(run, e.st) if b.t <= e.t][-1:]
        sector = e.f["sector"]
        if sector not in (1, 2, 5, 6):
            j.no(f"{who(run, e.st)} erased sector {sector}, which is not its to erase", e)
        elif running and sector == 5 + running[0].f["slot"]:
            j.no(f"{who(run, e.st)} erased the slot it was running from", e)
    # SESSION is stamped when the gateway processes the first GET. By then DATA may be in the slot already, so what
    # counts is the slot before the station's first frame: blank, or erased since the station's last transfer ended.
    for s in sessions:
        if s.f["blank"]:
            continue
        # The answer to that transfer is stamped late as well: it ended when its last block could have arrived.
        ended = [complete_at(run, s.st, r.f["id"], r.t)
                 for r in pick(run.drv, "JOURNAL", s.st, at="RESULT") if r.t < s.t and r.f["code"] not in (2, 3)]
        # A transfer that was cut has no answer, and it has left bytes in the slot all the same.
        begun = [x.t for x in sessions if x.st == s.st and x.f["slot"] == s.f["slot"] and x.t < s.t]
        if s.f["slot"] == 1 and not ended and not begun:
            continue  # slot B is blank from the factory and this is the station's first transfer into it
        later = [g.t for g in pick(run.drv, "GET", s.st, id=s.f["id"]) if g.t > s.t and g.f["off"] > 0]
        since, until = max(ended + begun, default=0), min(later, default=run.end_us)
        if not [e for e in pick(run.drv, "ERASE", s.st, sector=5 + s.f["slot"]) if since <= e.t <= until] and later:
            j.no(f"{who(run, s.st)} wrote a new image over a slot it had not erased", s)
    c, wrong = run.draw["c"], run.draw["wire"][2]
    offer = next(iter(pick(run.gw, "OFFER", c, "tx", id=wrong)), None)
    if offer and not pick(run.gw, "RESULT", c, "rx", id=wrong, code=3):
        j.no(f"{who(run, c)} did not answer the offer for the slot it was running from with RESULT code 3", offer)
    worst = 0
    for st in STATIONS:
        count = [e for e in pick(run.drv, "ERASE", st) if e.f["sector"] in (1, 2)]
        worst = max(worst, len(count))
        if len(count) > JOURNAL_ERASES:
            j.no(f"{who(run, st)} erased its journal {len(count)} times, {JOURNAL_ERASES} are allowed", count[JOURNAL_ERASES])
    return j.verdict("erase-discipline", f"every slot was blank before it was written, no running slot erased, at most {worst} journal erases")


def airtime_of(run: Run, st: int) -> tuple[int, int]:
    """Bytes on the radio for the station's transfers of the gateway's images, and the limit."""
    images = {e.f["id"]: e.f["size"] for e in pick(run.gw, "OFFER", st, "tx")}
    used = sum(OVERHEAD + 5 + e.f["len"] for e in pick(run.gw, "DATA", st, "tx"))
    used += sum(OVERHEAD + 7 for e in pick(run.gw, "GET", st, "rx")) + sum(OVERHEAD + 2 for e in pick(run.gw, "RESULT", st, "rx"))
    asked = {e.f["id"] for e in pick(run.gw, "GET", st, "rx")}
    return used, int(AIRTIME_FACTOR * sum(size for image, size in images.items() if image in asked))


def airtime(run: Run, v2: int, bad: int) -> Verdict:
    j, seen = Judge(), []
    for st in STATIONS:
        used, limit = airtime_of(run, st)
        seen.append(f"{who(run, st)} {used} of {limit}")
        if not limit:
            j.no(f"{who(run, st)} transferred nothing")
        elif used > limit:
            j.no(f"{who(run, st)} used {used} bytes of radio time, {limit} are allowed")
    return j.verdict("airtime", "bytes on the radio: " + ", ".join(seen))


def silences(run: Run, st: int) -> list[float]:
    times = [0, *(e.t for e in run.gw if e.st == st and e.way == "rx"), run.end_us]
    return [(b - a) / 1e6 for a, b in zip(times, times[1:])]


def no_silence(run: Run, v2: int, bad: int) -> Verdict:
    j = Judge()
    for st in STATIONS:
        if max(silences(run, st)) > SILENCE_S:
            j.no(f"the gateway heard nothing from {who(run, st)} for {max(silences(run, st)):.1f} s, {SILENCE_S:g} s are allowed")
    return j.verdict("no-silence", f"longest silence {max(max(silences(run, st)) for st in STATIONS):.1f} s")


CHECKS: tuple[Callable[[Run, int, int], Verdict], ...] = (
    all_updated, resume_after_cut, commit_cut, trial_cut, rollback, forged_rejected, downgrade_rejected,
    truncated_rejected, erase_discipline, airtime, no_silence)


def judge(run: Run) -> list[Verdict]:
    v2, bad = run.draw["wire"][3], run.draw["wire"][4]
    return [check(run, v2, bad) for check in CHECKS]


def numbers(run: Run) -> dict[str, float]:
    """The reference's distance to every limit (tools/margins.py)."""
    v2, bad = run.draw["wire"][3], run.draw["wire"][4]
    air = [airtime_of(run, st) for st in STATIONS]
    return {
        "journal_lag_bytes": largest_lag(run, {v2, bad})[0],
        "data_bytes": data_bytes(run, run.draw["a"], v2),
        "airtime_share": max((used / limit * AIRTIME_FACTOR for used, limit in air if limit), default=0.0),
        "silence_s": max(max(silences(run, st)) for st in STATIONS),
        "journal_erases": max(len([e for e in pick(run.drv, "ERASE", st) if e.f["sector"] in (1, 2)]) for st in STATIONS),
        "attempts": len([b for b in boots(run, run.draw["b"]) if b.f["image"] == V2_BAD]),
        "end_s": run.end_us / 1e6,
    }


if __name__ == "__main__":
    data = load(Path(sys.argv[1]))
    for verdict in judge(data):
        print("PASS" if verdict.ok else "FAIL", verdict.id, verdict.detail)
    print(json.dumps(numbers(data)))
