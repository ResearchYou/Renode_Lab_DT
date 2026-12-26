"""The level 2 checks of trusted/tools/cg_checks.py against accepted/l2_poll at seed 1 and damage."""
from __future__ import annotations

import re
import shutil
from collections import defaultdict, deque
from pathlib import Path

import pytest

import cg_checks
import check_smoke
import twin_run
from trusted.model.cg_plan import draw, rtu_frame

ROOT = Path(__file__).resolve().parents[1]
NODES = cg_checks.NODES
L2_GATEWAY = ROOT / "accepted" / "l2_poll"


@pytest.fixture(scope="session")
def l2_run(tmp_path_factory):
    out = tmp_path_factory.mktemp("l2_poll-s1")
    binary = twin_run.build(L2_GATEWAY, tmp_path_factory.mktemp("l2-build"))
    assert twin_run.run(binary, 1, 2, out) == []
    return out


@pytest.fixture(scope="session")
def plan_maps():
    plan = draw(1, 2)
    return plan, {a.n: (c, op, a) for c, op, a in plan.requests()}


def fails(verdicts):
    return {k for k, v in verdicts.items() if v.status == "fail"}


def copy_logs(src: Path, dst: Path) -> Path:
    dst.mkdir(parents=True, exist_ok=True)
    for node in NODES:
        shutil.copy(src / f"{node}.log", dst / f"{node}.log")
    return dst


def parsed(line: str):
    rows = check_smoke.parse_log(line)
    return rows[0] if rows else None


def set_field(line: str, field: str, value) -> str:
    return re.sub(rf"(?<!\w){field}=[^ ]*", lambda m: f"{field}={value}", line, count=1)


def set_hex(line: str, h: str) -> str:
    return re.sub(r"(?<!\w)hex=[0-9a-fA-F]*", f"hex={h}", line, count=1)


def set_time(line: str, t: int) -> str:
    return re.sub(r"^\d+", str(t), line, count=1)


def test_l2_poll_passes_all_fifteen_checks_at_seed_1(l2_run):
    verdicts = cg_checks.judge(l2_run, 1, 2)
    assert len(verdicts) == 15
    assert not fails(verdicts), {k: verdicts[k] for k in fails(verdicts)}
    assert all(v.facts > 0 for v in verdicts.values())


def test_damage_l2_late_repeat_stale_reply_fails_late_reply(l2_run, plan_maps, tmp_path):
    plan, by_n = plan_maps
    out = copy_logs(l2_run, tmp_path)
    late_pdu = {}
    for node in ("fridge", "rack"):
        for _, kind, f in check_smoke.parse_log((out / f"{node}.log").read_text()):
            if kind == "TX" and f.get("act") == "late":
                late_pdu[int(f["rule"])] = f["hex"][2:-4]
    hit = False
    for client in ("scada", "panel"):
        rep = next(a for c, op, a in plan.requests() if c == client and op.event == "late_repeat")
        la = next(a for c, op, a in plan.requests()
                  if c == client and op.event == "late" and a.pdu == rep.pdu)
        path = out / f"{client}.log"
        lines = path.read_text().splitlines()
        for i, line in enumerate(lines):
            p = parsed(line)
            if p and p[1] == "RX" and int(p[2]["n"]) == rep.n:
                lines[i] = set_hex(line, p[2]["hex"][:14] + late_pdu[la.n])
                hit = True
                break
        path.write_text("\n".join(lines) + "\n")
    assert hit
    verdicts = cg_checks.judge(out, 1, 2)
    assert fails(verdicts) == {"late-reply"}, {k: verdicts[k] for k in fails(verdicts)}
    assert "got the stale reply of request" in verdicts["late-reply"].why


def test_damage_l2_stall_other_client_rx_400ms_later_fails_stalled_client(l2_run, plan_maps, tmp_path):
    """Exception: replies fails too, because R7 is the same RX 400 ms after the device's last byte."""
    plan, by_n = plan_maps
    out = copy_logs(l2_run, tmp_path)
    logs = {n: check_smoke.parse_log((out / f"{n}.log").read_text()) for n in NODES}
    tx = defaultdict(list)
    for c in ("scada", "panel"):
        for t, kind, f in logs[c]:
            if kind == "TX":
                for j in range(int(f.get("adus", "1"))):
                    tx[int(f["n"]) + j].append(t)
    moved = None
    for c, op, a in plan.requests():
        if op.event != "stall" or a.n not in tx:
            continue
        t0, t1 = min(tx[a.n]), max(tx[a.n])
        other = "panel" if c == "scada" else "scada"
        for c2, op2, a2 in plan.requests():
            if c2 != other or a2.n not in tx:
                continue
            ft = min(tx[a2.n])
            if not t0 <= ft <= t1:
                continue
            path = out / f"{c2}.log"
            lines = path.read_text().splitlines()
            for i, line in enumerate(lines):
                p = parsed(line)
                if p and p[1] == "RX" and int(p[2]["n"]) == a2.n:
                    lines[i] = set_time(line, p[0] + 400000)
                    path.write_text("\n".join(lines) + "\n")
                    moved = (a.n, a2.n)
                    break
            if moved:
                break
        if moved:
            break
    assert moved is not None
    verdicts = cg_checks.judge(out, 1, 2)
    assert fails(verdicts) == {"stalled-client", "replies"}, {
        k: (verdicts[k].status, verdicts[k].why) for k in fails(verdicts)}
    assert "during the stall" in verdicts["stalled-client"].why


def test_damage_l2_old_answer_on_new_connection_fails_reconnect(l2_run, tmp_path):
    out = copy_logs(l2_run, tmp_path)
    hit = False
    for client in ("scada", "panel"):
        path = out / f"{client}.log"
        lines = path.read_text().splitlines()
        for i, line in enumerate(lines):
            p = parsed(line)
            if p and p[1] == "RX" and p[2].get("conn") == "2" and int(p[2].get("n", "-1")) > 0:
                lines[i] = set_field(line, "conn", 3)
                hit = True
                break
        if hit:
            path.write_text("\n".join(lines) + "\n")
            break
    assert hit
    verdicts = cg_checks.judge(out, 1, 2)
    assert fails(verdicts) == {"reconnect"}, {k: verdicts[k] for k in fails(verdicts)}
    assert "an old answer on a new connection" in verdicts["reconnect"].why


def test_damage_l2_served_pipeline_rx_removed_fails_queue(l2_run, plan_maps, tmp_path):
    plan, by_n = plan_maps
    out = copy_logs(l2_run, tmp_path)
    logs = {n: check_smoke.parse_log((out / f"{n}.log").read_text()) for n in NODES}
    hit = None
    for c, op, a in plan.requests():
        if op.event not in ("pipe4", "pipe8"):
            continue
        own = [f.get("hex", "")[2:-4] for node in ("fridge", "rack") for _, k, f in logs[node]
               if k == "TX" and int(f.get("rule", "-1")) == a.n]
        rxs = [(client, f) for client in ("scada", "panel") for _, k, f in logs[client]
               if k == "RX" and int(f.get("n", "-1")) == a.n]
        if rxs and own and rxs[0][1]["hex"][14:] == own[0]:
            client = rxs[0][0]
            path = out / f"{client}.log"
            lines = path.read_text().splitlines()
            keep = [line for line in lines
                    if not (parsed(line) and parsed(line)[1] == "RX"
                            and int(parsed(line)[2]["n"]) == a.n)]
            path.write_text("\n".join(keep) + "\n")
            hit = a.n
            break
    assert hit is not None
    verdicts = cg_checks.judge(out, 1, 2)
    assert fails(verdicts) == {"queue"}, {k: verdicts[k] for k in fails(verdicts)}
    assert f"n={hit} pipe" in verdicts["queue"].why


def test_damage_l2_pipeline_rx_0x06_with_bus_frame_fails_queue(l2_run, plan_maps, tmp_path):
    """A pipeline ADU answered 0x06 while its frame is on the bus: 'busy' must mean 'not done'."""
    plan, by_n = plan_maps
    out = copy_logs(l2_run, tmp_path)
    chosen = None
    for c, op, a in sorted(plan.requests(), key=lambda r: r[2].n != 250):
        if op.event not in ("pipe4", "pipe8"):
            continue
        logs = check_smoke.parse_log((out / f"{c}.log").read_text())
        rx = next(((t, f) for t, k, f in logs if k == "RX" and int(f.get("n", "-1")) == a.n), None)
        tx = next((t for t, k, f in logs
                   if k == "TX" and f.get("ev") == op.event and int(f.get("n", "-1")) == op.adus[0].n), None)
        if rx is not None and tx is not None:
            chosen = (c, op, a, tx, rx[1])
            break
    assert chosen is not None
    client, op, a, tx_t, rx_f = chosen
    path = out / f"{client}.log"
    lines = path.read_text().splitlines()
    hit = False
    for i, line in enumerate(lines):
        p = parsed(line)
        if p and p[1] == "RX" and int(p[2]["n"]) == a.n:
            h = p[2]["hex"]
            bad = h[:8] + "0003" + h[12:14] + f"{int(a.pdu[:2], 16) | 0x80:02x}06"
            lines[i] = set_time(set_field(set_hex(line, bad), "len", 9), tx_t + 2000)
            hit = True
            break
    assert hit
    path.write_text("\n".join(lines) + "\n")
    verdicts = cg_checks.judge(out, 1, 2)
    assert fails(verdicts) == {"queue"}, {k: (verdicts[k].status, verdicts[k].why) for k in fails(verdicts)}
    assert "answered 0x06 but sent on the bus" in verdicts["queue"].why


def test_damage_l2_swapped_pipeline_req_times_fail_queue(l2_run, plan_maps, tmp_path):
    plan, by_n = plan_maps
    out = copy_logs(l2_run, tmp_path)
    chosen = None
    for c, op, a in plan.requests():
        if op.event != "pipe4":
            continue
        found = []
        for n in (x.n for x in op.adus):
            for device in ("fridge", "rack"):
                path = out / f"{device}.log"
                for i, line in enumerate(path.read_text().splitlines()):
                    p = parsed(line)
                    if p and p[1] == "REQ" and int(p[2].get("rule", "-1")) == n:
                        found.append((device, i, p[0], n))
        if len(found) >= 2:
            chosen = found[:2]
            break
    assert chosen is not None
    (d1, i1, t1, n1), (d2, i2, t2, n2) = chosen
    for device, i, t in ((d1, i1, t2), (d2, i2, t1)):
        path = out / f"{device}.log"
        lines = path.read_text().splitlines()
        lines[i] = set_time(lines[i], t)
        path.write_text("\n".join(lines) + "\n")
    verdicts = cg_checks.judge(out, 1, 2)
    assert fails(verdicts) == {"queue"}, {k: verdicts[k] for k in fails(verdicts)}
    assert "REQ lines out of the order" in verdicts["queue"].why


def test_damage_l2_line_after_broadcast_40ms_later_fails_broadcast(l2_run, plan_maps, tmp_path):
    plan, by_n = plan_maps
    out = copy_logs(l2_run, tmp_path)
    rack_tx = defaultdict(deque)
    for t, kind, f in check_smoke.parse_log((out / "rack.log").read_text()):
        if kind == "TX":
            rack_tx[f.get("hex", "")].append(t)
    fridge_lines = (out / "fridge.log").read_text().splitlines()
    flog = check_smoke.parse_log("\n".join(fridge_lines))
    g = []
    for i, (t, kind, f) in enumerate(flog):
        if kind != "RX":
            continue
        dq = rack_tx.get(f.get("hex", ""))
        if dq and dq[0] <= t + 1000:
            dq.popleft()
        else:
            g.append((i, t, f))
    frame_hex = {a.n: rtu_frame(a.unit, bytes.fromhex(a.pdu)).hex()
                 for _, _, a in plan.requests()}
    bn = next(a.n for _, op, a in plan.requests() if op.event == "broadcast")
    pos = next(j for j, (_, _, f) in enumerate(g) if f.get("hex") == frame_hex[bn])
    _, bt, _ = g[pos]
    ni, _, _ = g[pos + 1]
    fridge_lines[ni] = set_time(fridge_lines[ni], bt + 40000)
    (out / "fridge.log").write_text("\n".join(fridge_lines) + "\n")
    verdicts = cg_checks.judge(out, 1, 2)
    assert fails(verdicts) == {"broadcast"}, {k: verdicts[k] for k in fails(verdicts)}
    assert "next bus frame 40000 us" in verdicts["broadcast"].why


def test_damage_l2_reserved_pdu_0b_fails_bad_requests(l2_run, plan_maps, tmp_path):
    plan, by_n = plan_maps
    out = copy_logs(l2_run, tmp_path)
    hit = False
    for c, op, a in plan.requests():
        if op.event != "reserved":
            continue
        path = out / f"{c}.log"
        lines = path.read_text().splitlines()
        for i, line in enumerate(lines):
            p = parsed(line)
            if p and p[1] == "RX" and int(p[2]["n"]) == a.n:
                lines[i] = set_hex(line, p[2]["hex"][:-2] + "0b")
                hit = True
                break
        if hit:
            path.write_text("\n".join(lines) + "\n")
            break
    assert hit
    verdicts = cg_checks.judge(out, 1, 2)
    assert fails(verdicts) == {"bad-requests"}, {k: verdicts[k] for k in fails(verdicts)}
    assert "response PDU" in verdicts["bad-requests"].why


def test_damage_l2_noclose_line_fails_bad_requests(l2_run, tmp_path):
    out = copy_logs(l2_run, tmp_path)
    path = out / "panel.log"
    lines = path.read_text().splitlines()
    hit = False
    for i, line in enumerate(lines):
        if " CLOSED_BY_SERVER " in line:
            lines[i] = line.replace(" CLOSED_BY_SERVER ", " NOCLOSE ", 1)
            hit = True
            break
    assert hit
    path.write_text("\n".join(lines) + "\n")
    verdicts = cg_checks.judge(out, 1, 2)
    assert fails(verdicts) == {"bad-requests"}, {k: verdicts[k] for k in fails(verdicts)}
    assert "no CLOSED_BY_SERVER line" in verdicts["bad-requests"].why

def test_damage_l2_eof_in_other_client_during_bad_length_fails_bad_requests(l2_run, plan_maps, tmp_path):
    """R22: a wrong length closes that connection only; an EOF in the other client's log from
    the bad-length op's TX until its next TX means the gateway closed both."""
    plan, by_n = plan_maps
    out = copy_logs(l2_run, tmp_path)
    op = next((c, o, a) for c, o, a in plan.requests() if o.event == "len300")
    c, o, a = op
    other = "panel" if c == "scada" else "scada"
    logs = check_smoke.parse_log((out / f"{c}.log").read_text())
    tx = next(t for t, k, f in logs if k == "TX" and int(f.get("n", "-1")) == a.n)
    path = out / f"{other}.log"
    lines = path.read_text().splitlines()
    at = next((i for i, line in enumerate(lines)
               if parsed(line) and parsed(line)[0] > tx + 1000), len(lines))
    lines.insert(at, f"{tx + 1000} EOF conn=1 n=0 errno=0")
    path.write_text("\n".join(lines) + "\n")
    verdicts = cg_checks.judge(out, 1, 2)
    assert fails(verdicts) == {"bad-requests"}, {k: verdicts[k] for k in fails(verdicts)}
    assert f"n={a.n} len300: the other client's connection was closed too" in verdicts["bad-requests"].why
