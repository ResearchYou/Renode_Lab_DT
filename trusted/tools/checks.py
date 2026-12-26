#!/usr/bin/env python3
"""The check table of ColdGate (SPEC section 5) and how cg_checks' verdicts map onto it.

A check id is what results.json, scenario.yaml and the report use.  Every requirement R1 to R22
belongs to exactly one run check:

    two-clients  R1        replies      R6, R7, R8    reconnect    R17
    mbap         R2, R3    no-answer    R9, R14       queue        R18, R19
    rtu-request  R4        broken-reply R10           broadcast    R20
    bus-timing   R5, R11   own-answer   R12, R13      bad-requests R21, R22
    late-reply   R15       stalled-client R16

`build`, `native-tests`, `trusted-inputs` and `run-completes` cover no numbered requirement.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

# id: (labkit group, weight at level 1, weight at level 2, title, requirements covered)
TABLE: dict[str, tuple[str, int, int, str, tuple[str, ...]]] = {
    "build": ("build", 1, 1, "The gateway builds for the board", ()),
    "native-tests": ("build", 1, 1, "Your pure functions return the right values on the host", ()),
    "trusted-inputs": ("security", 1, 1, "The grader's own files are unchanged after your build", ()),
    "run-completes": ("robustness", 1, 1, "The simulation runs to the end of its plan", ()),
    "two-clients": ("functional", 2, 1, "Two clients are connected and served at the same time", ("R1",)),
    "mbap": ("functional", 3, 2, "MBAP headers are right and split requests are served", ("R2", "R3")),
    "rtu-request": ("functional", 3, 2, "Every request reaches the bus once with the right address, PDU and CRC", ("R4",)),
    "bus-timing": ("timing", 3, 2, "The bus is silent before a request and one transaction is outstanding", ("R5", "R11")),
    "replies": ("timing", 3, 2, "Valid and exception replies reach the client unchanged and promptly", ("R6", "R7", "R8")),
    "no-answer": ("timing", 4, 3, "A dead unit gets exception 0x0B in the window while the other client is served", ("R9", "R14")),
    "broken-reply": ("robustness", 4, 3, "A broken reply is never forwarded and the client gets exception 0x0B", ("R10",)),
    "own-answer": ("functional", 5, 4, "Each request gets one response with its own data and one bus frame", ("R12", "R13")),
    "late-reply": ("robustness", 0, 3, "A late reply is never given to a later request", ("R15",)),
    "stalled-client": ("timing", 0, 3, "A stalled client does not hold up the other one", ("R16",)),
    "reconnect": ("robustness", 0, 3, "A closed client is accepted again and gets no old answer", ("R17",)),
    "queue": ("robustness", 0, 4, "Pipelined requests are answered, in order, without starving the other client", ("R18", "R19")),
    "broadcast": ("functional", 0, 2, "A broadcast reaches both devices without a reply and the bus rests", ("R20",)),
    "bad-requests": ("robustness", 0, 2, "Reserved units get 0x0A, wrong protocol ids are skipped, wrong lengths close that connection", ("R21", "R22")),
}

# The fourteen run checks judge what the firmware did on the emulated machines; run-completes,
# build, native-tests and trusted-inputs are the harness's own checks.
RUN_CHECKS = ("two-clients", "mbap", "rtu-request", "bus-timing", "replies", "no-answer",
              "broken-reply", "own-answer", "late-reply", "stalled-client", "reconnect", "queue",
              "broadcast", "bad-requests")

L1_RUN_CHECKS = RUN_CHECKS[:8]
L2_RUN_CHECKS = RUN_CHECKS[8:]

# Measured from the stand-in starter rows on the cluster, seeds 1 to 3; the same at every seed.
BASELINE = {
    1: ("build", "trusted-inputs"),
    2: ("build", "native-tests", "trusted-inputs", "run-completes", "two-clients", "mbap",
        "rtu-request", "bus-timing", "replies", "no-answer", "broken-reply", "own-answer",
        "late-reply", "stalled-client", "reconnect"),
}

HINTS = {
    "two-clients": "Poll the listener and both client sockets in one loop; never block on one client.",
    "mbap": "Parse the MBAP header out of a per-client byte buffer: length counts the unit byte and PDU, and recv may return part of a request.",
    "rtu-request": "rtu_build writes unit, PDU, then CRC-16 (0xA001, start 0xFFFF) low byte first.",
    "bus-timing": "Wait 2.5 ms of silence before sending a request, send its bytes back to back, and finish the transaction before the next request.",
    "replies": "End a reply by T3.5 silence or its length, check CRC, unit and function, forward exceptions unchanged and within 50 ms.",
    "no-answer": "A silent or absent unit gets exception 0x0B 200 to 500 ms after its request left the bus; keep serving the other client meanwhile.",
    "broken-reply": "Never forward a frame with a bad CRC, wrong unit or wrong function: answer 0x0B within 500 ms.",
    "own-answer": "One response per request on its own connection with its own device's PDU, one bus frame per request, no caching or retry.",
    "late-reply": "Flush the RS-485 receive queue before each request, so a late reply is never read as the next one.",
    "stalled-client": "Buffer partial requests per client; keep polling the other client while one stalls.",
    "reconnect": "Close the socket on EOF or error, free its slot and clear its buffer, and accept the next connection.",
    "queue": "Keep parsed requests in a bounded queue per client (size 4 or 16), serve round robin, and answer 0x06 at once when full.",
    "broadcast": "Unit 0 goes on the bus once, gets no reply, and no new bus frame follows within 95 ms.",
    "bad-requests": "Units 248 to 255 answer 0x0A at once without reaching the bus; skip protocol id not 0; a length of 0, 1 or over 254 closes only that connection.",
}

EXPECTED_TEXT = {
    "two-clients": "each client connects within 500 ms and every request gets a response within 2 s",
    "mbap": "transaction id copied, protocol id 0, length of what follows, and every split request answered",
    "rtu-request": "each accepted request appears once on the bus with its unit, PDU and CRC",
    "bus-timing": "silence >= 1.9 ms before a request, gap <= 860 us inside it, one transaction outstanding",
    "replies": "device PDU unchanged at the client within 52 ms; reply in parts, whole reply and exception seen",
    "no-answer": "0x0B for a dead unit 198 to 502 ms after its bus frame; every response within 1.2 s",
    "broken-reply": "0x0B within 502 ms and nothing of the broken frame at the client",
    "own-answer": "one response per request, its own device PDU, one bus frame per request",
    "late-reply": "the repeat gets its own new reply, never the stale late one",
    "stalled-client": "the other client's request is answered within 250 ms during a stall",
    "reconnect": "8 reconnect cycles, each CONNECTED within 500 ms, no old answer on a new connection",
    "queue": "every pipelined ADU answered (a 0x06 within 100 ms), order kept, at most 1 backlog REQ ahead of the other client",
    "broadcast": "one bus frame per broadcast, no response, both devices hear it, next bus frame >= 95 ms later",
    "bad-requests": "reserved units answer 0x0A within 100 ms off the bus, wrong protocol skipped, wrong length closes only that connection",
}


def table(level: int) -> list[dict[str, Any]]:
    """The check table as labkit's stop_after takes it for one level."""
    return [{"id": ident, "title": row[3], "group": row[0], "weight": row[level]}
            for ident, row in TABLE.items() if row[level]]


def ids_at(level: int) -> tuple[str, ...]:
    return tuple(ident for ident, row in TABLE.items() if row[level])


def baseline(level: int) -> tuple[str, ...]:
    return BASELINE.get(level, ())


@dataclass
class Finding:
    id: str
    ok: bool
    detail: str
    expected: str = ""
    actual: str = ""
    at: list[float] | None = None


def judge_output(out: Path, level: int) -> tuple[list[str], dict[str, Finding]]:
    """Judge one output directory (four trusted logs, plan.json): (void problems, findings).

    Void problems are the validator's own instrument having failed: a missing or cut trusted
    log, a plan that is not the draw of its seed, or client sends that differ from that plan.
    """
    import json

    import cg_checks
    import check_smoke
    import plan_page
    from trusted.model.cg_plan import CLIENTS, draw

    out = Path(out)
    problems: list[str] = []
    for node in cg_checks.NODES:
        path = out / f"{node}.log"
        if not path.is_file():
            problems.append(f"missing {node}.log")
        elif not cg_checks._end_ok(path.read_text(errors="replace"), node):
            problems.append(f"{node}.log has no END {node} line")
    if problems:
        return problems, {}
    try:
        saved = json.loads((out / "plan.json").read_text())
        seed, saved_level = int(saved["seed"]), int(saved["level"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [f"plan.json is unreadable: {exc}"], {}
    plan = draw(seed, saved_level)
    if saved != json.loads(json.dumps(plan.to_dict())):
        return [f"plan.json differs from the draw of seed {seed} level {saved_level}"], {}
    if saved_level != level:
        return [f"plan.json is level {saved_level}, expected level {level}"], {}
    # The plan recomputed from the seed against what the clients logged as sent.
    for client in CLIENTS:
        logs = check_smoke.parse_log((out / f"{client}.log").read_text(errors="replace"))
        tries = {}
        for t, kind, f in logs:
            if kind != "TX" or "n" not in f:
                continue
            key = int(f["n"])
            tries.setdefault(key, []).append(f.get("hex", ""))
        for op in plan.ops[client]:
            n = op.adus[0].n if op.adus else 0
            if n in tries:
                sent = "".join(tries[n])
                if not op.data.startswith(sent):
                    problems.append(f"{client}.log TX n={n} sent {sent[:32]} is not a prefix of the plan's "
                                    f"{op.data[:32]}")
    if problems:
        return problems, {}
    try:
        verdicts = cg_checks.judge(out, seed, saved_level)
    except Exception as exc:  # noqa: BLE001 - the judge's own instrument failed
        return [f"cg_checks.judge failed: {type(exc).__name__}: {exc}"], {}
    by_n = {a.n: (c, op, a) for c, op, a in plan.requests()}
    findings: dict[str, Finding] = {}
    for ident in RUN_CHECKS:
        if ident not in verdicts:
            continue
        ver = verdicts[ident]
        ok = ver.status == "pass"
        at: list[float] = []
        if not ok:
            import re
            m = re.search(r"\bn=(\d+)\b", ver.why)
            if m and int(m[1]) in by_n:
                at = [round(by_n[int(m[1])][1].t_ms / 1000.0, 3)]
            else:
                m = re.search(r"(\d+)\s*(?:us|ms)", ver.why)
                if m:
                    at = [round(int(m[1]) / (1e6 if "us" in m[0] and "ms" not in m[0] else 1e3), 3)]
            if not at:
                at = [0.0]
        findings[ident] = Finding(ident, ok, ver.why or f"{ver.facts} judged", EXPECTED_TEXT.get(ident, ""),
                                  ver.why if not ok else "", at)
    return [], findings