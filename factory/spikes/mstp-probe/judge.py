#!/usr/bin/env python3
"""Validator sketch: judge a ring run from the bus model's log and the plan alone.

    python3 judge.py bus.log plan.txt          findings and a SUMMARY line
    python3 judge.py --frames bus.log          the frames of the log, one per line

Nothing here depends on the firmware's poll order or frequency, or on whether it answers a
request at once or postpones it.
"""
import sys

TS, MAX_MASTER = 5, 31
NO_TOKEN_US, SLOT_US, TOL_US = 500000, 10000, 2500
USE_US = 15000            # first byte after the token or a poll
USAGE_US = (20000, 37500) # silence before a token retry or the next poll after a lost successor
REPLY_US = 250000         # reply or Reply Postponed
LATER_US = 2000000        # the postponed data
TOKEN, PFM, PFM_REPLY, DER, DATA, POSTPONED = 0, 1, 2, 5, 6, 7


def crc(data, start, poly):
    for b in data:
        start ^= b
        for _ in range(8):
            start = (start >> 1) ^ (poly if start & 1 else 0)
    return start


def read(path):
    """Frames (t0, t1, who, type, dst, src, data, good) and the model's events."""
    parts, frames, events = {}, [], []
    for line in open(path, encoding="ascii"):
        w = line.split()
        t = int(w[0])
        if w[1] == "EV":
            events.append((t, w[2:]))
            continue
        if w[1] == "TX":
            who, byte = int(w[2]), int(w[3], 16)
        elif w[1] == "RX":
            who, byte = "fw", int(w[2], 16)
        else:
            continue
        buf = parts.setdefault(who, [])
        if not buf and byte != 0x55:
            continue
        if len(buf) == 1 and byte != 0xFF:
            del buf[:]
            continue
        buf.append((t, byte))
        if len(buf) < 8:
            continue
        v = [b for _, b in buf]
        length = v[5] * 256 + v[6]
        head = crc(v[2:8], 0xFF, 0x81) == 0x55
        if head and len(v) < (10 + length if length else 8):
            continue
        good = head and (not length or crc(v[8:], 0xFFFF, 0x8408) == 0xF0B8)
        frames.append((buf[0][0], t, who, v[2], v[3], v[4], bytes(v[8:8 + length]), good))
        del buf[:]
    frames.sort(key=lambda f: (f[0], f[1]))
    return frames, events


def judge(frames, events, end_us):
    out, seen = [], {}

    def bad(check, t, text):
        out.append((check, t, text))

    def measured(what, us):
        seen.setdefault(what, []).append(us)

    def after(t, limit=None):
        """The first firmware frame that starts after t (and within limit)."""
        for f in frames:
            if f[2] == "fw" and f[0] >= t and (limit is None or f[0] <= t + limit):
                return f
        return None

    holding, data_sent, successor = False, 0, None
    last = 0                  # time of the last byte on the bus
    pending_token = None      # (dst, end, resends) of a token the firmware passed
    owed = None               # what a model frame to the firmware asks for
    requests = []
    for i, (t0, t1, who, ftype, dst, src, data, good) in enumerate(frames):
        silence = t0 - last
        if who == "fw":
            if not good:
                bad("frame-check", t0, "bad check value")
            if src != TS:
                bad("frame-check", t0, f"source {src}")
            if owed and ftype in owed[0] and dst == owed[1]:
                owed = None                               # the answer that was asked for
            elif holding:
                if pending_token:
                    ndst, pend, resends = pending_token
                    gap = t0 - pend
                    if ftype == TOKEN and dst == ndst and resends == 0:
                        measured("retry", gap)
                        if not USAGE_US[0] <= gap <= USAGE_US[1]:
                            bad("retry-time", t0, f"token resent after {gap} us")
                        pending_token = (ndst, t1, 1)
                    elif ftype == PFM:
                        measured("search", gap)
                        if resends == 0:
                            bad("no-retry", t0, f"gave up on {ndst} without a resend")
                        if not USAGE_US[0] <= gap <= USAGE_US[1]:
                            bad("retry-time", t0, f"search after {gap} us")
                        pending_token, successor = None, None
                    else:
                        bad("out-of-turn", t0, f"type {ftype} while {ndst} has {gap} us to answer")
            elif silence >= NO_TOKEN_US - 1000:
                slot = NO_TOKEN_US + SLOT_US * TS
                measured("regen", silence)
                if silence < slot - TOL_US:
                    bad("regen-early", t0, f"after {silence} us of silence, slot opens at {slot}")
                elif silence > slot + SLOT_US:
                    bad("regen-late", t0, f"after {silence} us of silence")
                holding, data_sent = True, 0
            else:
                bad("out-of-turn", t0, f"type {ftype} to {dst} without the token")
            if ftype == TOKEN and holding and dst != TS:
                if successor is not None and dst != successor:
                    bad("successor", t0, f"token to {dst}, the station that answered is {successor}")
                if not (pending_token and pending_token[0] == dst):
                    pending_token = (dst, t1, 0)
            if ftype in (DATA, DER) and holding:
                asked = any(r[2] == dst and not r[3] for r in requests)
                data_sent += 1
                if data_sent > 1:
                    bad("frames-per-token", t0, f"data frame {data_sent} in one token")
                if asked and dst != 255:
                    pass
            for r in requests:
                if ftype == DATA and dst == r[2] and not r[3] and data[2:6] == r[1]:
                    r[3] = True
                    measured("reply" if not r[4] else "later", t1 - r[0])
                    if t0 - r[0] > (LATER_US if r[4] else REPLY_US):
                        bad("reply-late", t0, "data too late")
                elif ftype == POSTPONED and dst == r[2] and not r[4] and not r[3]:
                    r[4] = True
                    measured("postponed", t0 - r[0])
        else:
            if owed and t0 - owed[2] > owed[3]:
                bad(owed[4], owed[2], "not answered in time")
            owed = None
            if pending_token and good and dst != TS:
                pending_token, holding = None, False      # someone else is using the bus
            elif pending_token:
                pending_token, holding = None, False
            if holding and not (ftype == PFM_REPLY and dst == TS):
                holding = False
            if silence >= NO_TOKEN_US + SLOT_US * (TS + 1):
                bad("no-regen", last, f"bus silent {silence} us until a model station spoke")
            if good and dst == TS:
                if ftype == TOKEN:
                    holding, data_sent = True, 0
                    reply = after(t1)
                    gap = reply[0] - t1 if reply else None
                    nxt = frames[i + 1] if i + 1 < len(frames) else None
                    if nxt and (nxt[2] != "fw" or nxt[0] - t1 > USE_US):
                        bad("token-use", t1, f"token not used within {USE_US} us")
                    elif gap is not None:
                        measured("token-use", gap)
                elif ftype == PFM:
                    owed = ((PFM_REPLY,), src, t1, USE_US, "poll-answer")
                    reply = after(t1, USE_US)
                    if reply and reply[3] == PFM_REPLY:
                        measured("poll-answer", reply[0] - t1)
                    else:
                        bad("poll-answer", t1, "poll for this station not answered")
                elif ftype == PFM_REPLY:
                    successor = src
                elif ftype == DER:
                    owed = ((DATA, POSTPONED), src, t1, REPLY_US, "reply-time")
                    requests.append([t1, data[2:6], src, False, False])
        last = max(last, t1)
    if end_us - last >= NO_TOKEN_US + SLOT_US * (TS + 1):
        bad("no-regen", last, f"bus silent from here to the end")
    for r in requests:
        if not r[3]:
            bad("reply-missing", r[0], "request never got its number")
    for t, ev in events:
        if ev[0] == "stop" and not any(f[2] == "fw" and f[0] > t for f in frames):
            bad("alive", t, "no frame after a station stopped")
        if ev[0] == "join" and not any(f[2] == "fw" and f[3] == TOKEN and f[4] == int(ev[1]) and f[0] > t
                                       for f in frames):
            bad("new-master", t, f"station {ev[1]} never got the token from this station")
        if ev[0] == "noise":
            f = next((f for f in frames if f[2] != "fw" and f[0] >= t), None)
            nxt = next((g for g in frames if f and g[0] > f[1]), None)
            if nxt and nxt[2] == "fw":
                bad("noise", nxt[0], f"reaction to a {ev[1]} frame")
    return out, seen


def main(argv):
    if argv[0] == "--frames":
        for f in read(argv[1])[0]:
            print(f[0], f[1], f[2], f"type={f[3]} dst={f[4]} src={f[5]} {f[6].hex()} good={int(f[7])}")
        return 0
    frames, events = read(argv[0])
    plan = dict(line.split(" ", 1) for line in open(argv[1], encoding="ascii").read().split("\n") if " " in line)
    out, seen = judge(frames, events, int(plan["end_us"]))
    counts = {}
    for check, t, text in out:
        counts[check] = counts.get(check, 0) + 1
        if counts[check] <= 2:
            print(f"FINDING {check} t={t} {text}")
    for what, v in sorted(seen.items()):
        v = sorted(v)
        print(f"MEASURED {what} n={len(v)} min={v[0]} med={v[len(v) // 2]} max={v[-1]}")
    fw = sum(f[2] == "fw" for f in frames)
    print(f"SUMMARY {'fail' if out else 'pass'} frames={len(frames)} fw={fw} findings="
          + (",".join(f"{k}:{n}" for k, n in sorted(counts.items())) or "none"))
    return 1 if out else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
