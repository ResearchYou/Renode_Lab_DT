"""The level 1 checks of trusted/tools/cg_checks.py: accepted, smoke, damaged logs and board runs."""
from __future__ import annotations

import re
import shutil
from collections import defaultdict, deque
from pathlib import Path

import pytest

import cg_checks
import check_smoke
import twin_run
from trusted.model.cg_plan import draw

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = Path.home() / "lab-scratch" / "cg05"
RUNS = SCRATCH / "runs"
NODES = cg_checks.NODES
GATEWAYS = {
    "poll_200": ROOT / "accepted" / "poll_200",
    "threads_450": ROOT / "accepted" / "threads_450",
    "smoke": ROOT / "trusted" / "smoke" / "gw",
}


@pytest.fixture(scope="session")
def binaries():
    return {name: twin_run.build(tree, SCRATCH / ".twin-build") for name, tree in GATEWAYS.items()}


@pytest.fixture(scope="session")
def runs(binaries):
    out = {}
    for name in ("poll_200", "threads_450", "smoke"):
        where = RUNS / name / "s1"
        assert twin_run.run(binaries[name], 1, 1, where) == []
        out[name] = where
    return out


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


def plan_maps(seed=1):
    plan = draw(seed, 1)
    reqs = plan.requests()
    return {a.n: (c, op, a) for c, op, a in reqs}


BY_N = plan_maps()


def answered(n: int) -> bool:
    op = BY_N[n][1]
    return op.event not in cg_checks.DEAD and op.event not in cg_checks.BROKEN


# ------------------------------------------------------------------ 1 and 2
@pytest.mark.parametrize("gateway", ["poll_200", "threads_450"])
def test_accepted_gateway_passes(runs, gateway):
    verdicts = cg_checks.judge(runs[gateway], 1)
    assert not fails(verdicts), {k: verdicts[k] for k in fails(verdicts)}
    assert all(v.facts > 0 for v in verdicts.values())


@pytest.mark.parametrize("gateway", ["poll_200", "threads_450"])
@pytest.mark.parametrize("seed", [549, 970])
def test_accepted_gateway_passes_seeds_549_and_970(binaries, tmp_path, gateway, seed):
    out = tmp_path / f"{gateway}-s{seed}"
    assert twin_run.run(binaries[gateway], seed, 1, out) == []
    verdicts = cg_checks.judge(out, seed)
    assert not fails(verdicts), {k: verdicts[k] for k in fails(verdicts)}


def test_smoke_gateway_verdicts(runs):
    verdicts = cg_checks.judge(runs["smoke"], 1)
    assert fails(verdicts) == {"mbap", "no-answer", "broken-reply"}, {
        k: (v.status, v.why) for k, v in verdicts.items() if v.status == "fail"}
    assert "no response" in verdicts["no-answer"].why


# ------------------------------------------------------------------ 3a to 3i
def test_damage_a_swapped_answers_fail_own_answer(runs, tmp_path):
    out = copy_logs(runs["poll_200"], tmp_path)
    path = out / "scada.log"
    lines = path.read_text().splitlines()
    cand = []
    for i, line in enumerate(lines):
        p = parsed(line)
        if not p:
            continue
        t, kind, f = p
        if kind != "RX":
            continue
        n = int(f["n"])
        if n in BY_N and answered(n):
            h = f["hex"]
            cand.append((i, n, h[:14], h[14:], len(h)))
    pair = next(((x, y) for j, x in enumerate(cand) for y in cand[j + 1:]
                 if x[4] == y[4] and x[3] != y[3]), None)
    assert pair is not None
    (i, _, hi, pi, _), (j, _, hj, pj, _) = pair
    lines[i] = set_hex(lines[i], hi + pj)
    lines[j] = set_hex(lines[j], hj + pi)
    path.write_text("\n".join(lines) + "\n")
    verdicts = cg_checks.judge(out, 1)
    assert fails(verdicts) == {"own-answer"}, {k: verdicts[k] for k in fails(verdicts)}
    assert "got the answer of request" in verdicts["own-answer"].why


def test_damage_b_flipped_pdu_digit_fails_replies(runs, tmp_path):
    out = copy_logs(runs["poll_200"], tmp_path)
    path = out / "scada.log"
    tx_pdus = set()
    for node in ("fridge", "rack"):
        for _, kind, f in check_smoke.parse_log((out / f"{node}.log").read_text()):
            if kind == "TX":
                tx_pdus.add(f["hex"][2:-4])
    lines = path.read_text().splitlines()
    hit = False
    for i, line in enumerate(lines):
        p = parsed(line)
        if not p or hit:
            continue
        t, kind, f = p
        if kind != "RX":
            continue
        n = int(f["n"])
        if n not in BY_N or not answered(n):
            continue
        h = f["hex"]
        pdu = h[14:]
        for pos in range(len(pdu)):
            for digit in "0123456789abcdef":
                if digit == pdu[pos]:
                    continue
                new_pdu = pdu[:pos] + digit + pdu[pos + 1:]
                if new_pdu in tx_pdus:
                    continue
                lines[i] = set_hex(line, h[:14] + new_pdu)
                hit = True
                break
            if hit:
                break
        if hit:
            break
    assert hit
    path.write_text("\n".join(lines) + "\n")
    verdicts = cg_checks.judge(out, 1)
    assert fails(verdicts) == {"replies"}, {k: verdicts[k] for k in fails(verdicts)}
    assert "not what the device sent" in verdicts["replies"].why


def test_damage_c_bad_tid_and_n_minus_1_fails_mbap(runs, tmp_path):
    out = copy_logs(runs["poll_200"], tmp_path)
    path = out / "scada.log"
    used = {a.tid for _, _, a in BY_N.values()}
    new_tid = next(x for x in range(0x10000) if x not in used)
    lines = path.read_text().splitlines()
    hit = False
    for i, line in enumerate(lines):
        p = parsed(line)
        if not p or hit:
            continue
        t, kind, f = p
        if kind != "RX":
            continue
        n = int(f["n"])
        if n in BY_N and BY_N[n][1].event == "b2b" and answered(n):
            h = f["hex"]
            lines[i] = set_field(set_hex(line, f"{new_tid:04x}" + h[4:]), "n", -1)
            hit = True
    assert hit
    path.write_text("\n".join(lines) + "\n")
    verdicts = cg_checks.judge(out, 1)
    assert fails(verdicts) == {"mbap", "own-answer"}, {k: verdicts[k] for k in fails(verdicts)}
    assert "a response with a transaction id no request has" in verdicts["mbap"].why
    assert "no response" in verdicts["own-answer"].why


def test_damage_d_dead_reply_400ms_later_fails_no_answer(runs, tmp_path):
    out = copy_logs(runs["poll_200"], tmp_path)
    lines = (out / "scada.log").read_text().splitlines()
    hit = False
    for i, line in enumerate(lines):
        p = parsed(line)
        if not p or hit:
            continue
        t, kind, f = p
        if kind != "RX":
            continue
        n = int(f["n"])
        if n in BY_N and BY_N[n][1].event in cg_checks.DEAD:
            lines[i] = set_time(line, t + 400000)
            hit = True
    assert hit
    (out / "scada.log").write_text("\n".join(lines) + "\n")
    verdicts = cg_checks.judge(out, 1)
    assert fails(verdicts) == {"no-answer"}, {k: verdicts[k] for k in fails(verdicts)}
    assert "0x0B after" in verdicts["no-answer"].why


def test_damage_e_broken_reply_with_device_pdu_fails_broken_reply(runs, tmp_path):
    out = copy_logs(runs["poll_200"], tmp_path)
    bad = {}
    for node in ("fridge", "rack"):
        for _, kind, f in check_smoke.parse_log((out / f"{node}.log").read_text()):
            if kind == "TX":
                bad[int(f["rule"])] = f["hex"][2:-4]
    lines = (out / "scada.log").read_text().splitlines()
    hit = False
    for i, line in enumerate(lines):
        p = parsed(line)
        if not p or hit:
            continue
        t, kind, f = p
        if kind != "RX":
            continue
        n = int(f["n"])
        if n in BY_N and BY_N[n][1].event in cg_checks.BROKEN and n in bad:
            h = f["hex"]
            new_pdu = bad[n]
            total = 7 + len(bytes.fromhex(new_pdu))
            new_h = h[:8] + f"{total - 6:04x}" + h[12:14] + new_pdu
            lines[i] = set_field(set_hex(line, new_h), "len", total)
            hit = True
    assert hit
    (out / "scada.log").write_text("\n".join(lines) + "\n")
    verdicts = cg_checks.judge(out, 1)
    assert fails(verdicts) == {"broken-reply"}, {k: verdicts[k] for k in fails(verdicts)}
    assert "response PDU" in verdicts["broken-reply"].why and " not 8" in verdicts["broken-reply"].why


def test_damage_f_silence_1200_fails_bus_timing(runs, tmp_path):
    out = copy_logs(runs["poll_200"], tmp_path)
    fridge_lines = (out / "fridge.log").read_text().splitlines()
    rack_lines = (out / "rack.log").read_text().splitlines()
    rack_rx = []
    for i, line in enumerate(rack_lines):
        p = parsed(line)
        if p and p[1] == "RX":
            rack_rx.append((i, p[0], p[2]["hex"]))
    hit = None
    for i, line in enumerate(fridge_lines):
        p = parsed(line)
        if not p or p[1] != "RX":
            continue
        t, _, f = p
        if f["silence"] == "-1":
            continue
        other = next((j for j, rt, rh in rack_rx if rh == f["hex"] and abs(rt - t) <= 5000), None)
        if other is not None:
            hit = (i, other)
            break
    assert hit is not None
    fi, ri = hit
    fridge_lines[fi] = set_field(fridge_lines[fi], "silence", 1200)
    rack_lines[ri] = set_field(rack_lines[ri], "silence", 1200)
    (out / "fridge.log").write_text("\n".join(fridge_lines) + "\n")
    (out / "rack.log").write_text("\n".join(rack_lines) + "\n")
    verdicts = cg_checks.judge(out, 1)
    assert fails(verdicts) == {"bus-timing"}, {k: verdicts[k] for k in fails(verdicts)}
    assert "silence=1200" in verdicts["bus-timing"].why


def test_damage_f_silence_1800_fails_1900_passes(runs, tmp_path):
    out = copy_logs(runs["poll_200"], tmp_path)
    fridge_lines = (out / "fridge.log").read_text().splitlines()
    rack_lines = (out / "rack.log").read_text().splitlines()
    rack_rx = []
    for i, line in enumerate(rack_lines):
        p = parsed(line)
        if p and p[1] == "RX":
            rack_rx.append((i, p[0], p[2]["hex"]))
    hit = None
    for i, line in enumerate(fridge_lines):
        p = parsed(line)
        if not p or p[1] != "RX":
            continue
        t, _, f = p
        if f["silence"] == "-1":
            continue
        other = next((j for j, rt, rh in rack_rx if rh == f["hex"] and abs(rt - t) <= 5000), None)
        if other is not None:
            hit = (i, other)
            break
    assert hit is not None
    fi, ri = hit
    for value, expected_fail in ((1800, True), (1900, False)):
        fridge_lines[fi] = set_field(fridge_lines[fi], "silence", value)
        rack_lines[ri] = set_field(rack_lines[ri], "silence", value)
        (out / "fridge.log").write_text("\n".join(fridge_lines) + "\n")
        (out / "rack.log").write_text("\n".join(rack_lines) + "\n")
        verdicts = cg_checks.judge(out, 1)
        if expected_fail:
            assert fails(verdicts) == {"bus-timing"}, {k: verdicts[k] for k in fails(verdicts)}
            assert "silence=1800" in verdicts["bus-timing"].why
        else:
            assert not fails(verdicts), {k: verdicts[k] for k in fails(verdicts)}


def test_damage_g_duplicate_bus_frame_fails_own_answer(runs, tmp_path):
    out = copy_logs(runs["poll_200"], tmp_path)
    flines = (out / "fridge.log").read_text().splitlines()
    rlines = (out / "rack.log").read_text().splitlines()
    rack_tx = defaultdict(deque)
    for line in rlines:
        p = parsed(line)
        if p and p[1] == "TX":
            rack_tx[p[2]["hex"]].append(p[0])
    g = []
    for i, line in enumerate(flines):
        p = parsed(line)
        if not p or p[1] != "RX":
            continue
        t, _, f = p
        dq = rack_tx.get(f["hex"])
        if dq and dq[0] <= t + 1000:
            dq.popleft()
        else:
            g.append((i, t, line))
    assert g
    i, t, line = g[-1]
    new_t = t + 300000
    dup = set_time(line, new_t)
    at = len(flines)
    for j, raw in enumerate(flines):
        p = parsed(raw)
        if p and p[0] > new_t:
            at = j
            break
    if at == len(flines) and flines and parsed(flines[-1]) and parsed(flines[-1])[1] == "END":
        at = len(flines) - 1
    flines.insert(at, dup)
    (out / "fridge.log").write_text("\n".join(flines) + "\n")
    verdicts = cg_checks.judge(out, 1)
    assert fails(verdicts) == {"own-answer"}, {k: verdicts[k] for k in fails(verdicts)}
    assert "sent 2 times" in verdicts["own-answer"].why


def test_damage_h_removed_device_tx_fails_own_answer(runs, tmp_path):
    """A device TX line removed and nothing else: own-answer fails, "answered without its device"
    (the removed reply was the one device frame that matched that request's response)."""
    out = copy_logs(runs["poll_200"], tmp_path)
    lines = (out / "fridge.log").read_text().splitlines()
    at = next(i for i, line in enumerate(lines) if (parsed(line) or (0, ""))[1] == "TX")
    lines.pop(at)
    (out / "fridge.log").write_text("\n".join(lines) + "\n")
    verdicts = cg_checks.judge(out, 1)
    assert fails(verdicts) == {"own-answer"}, {k: verdicts[k] for k in fails(verdicts)}
    assert "answered without its device" in verdicts["own-answer"].why


def test_panel_rx_after_10s_removed_fails_two_clients(runs, tmp_path):
    out = copy_logs(runs["poll_200"], tmp_path)
    lines = (out / "panel.log").read_text().splitlines()
    kept = []
    removed = 0
    for line in lines:
        p = parsed(line)
        if p and p[1] == "RX" and p[0] >= 10_000_000:
            removed += 1
            continue
        kept.append(line)
    assert removed > 0
    (out / "panel.log").write_text("\n".join(kept) + "\n")
    verdicts = cg_checks.judge(out, 1)
    assert "two-clients" in fails(verdicts), {k: verdicts[k] for k in fails(verdicts)}
    assert "no response within 2 s" in verdicts["two-clients"].why


def test_damage_i_cut_scada_exits_3(runs, tmp_path, capsys):
    out = copy_logs(runs["poll_200"], tmp_path)
    lines = (out / "scada.log").read_text().splitlines()
    (out / "scada.log").write_text("\n".join(lines[:50]) + "\n")
    rc = cg_checks.main([str(out), "--seed", "1"])
    assert rc == 3
    assert "scada.log" in capsys.readouterr().err


# ------------------------------------------------------------------ 4 board runs
HOME = Path.home()
BOARD = [
    (HOME / "lab-runs/cg05/poll200-s1/output/output/s1", 1, "poll_200-s1"),
    (HOME / "lab-runs/cg05/poll200-s2/output/output/s2", 2, "poll_200-s2"),
    (HOME / "lab-runs/cg05/threads450-s1/output/output/s1", 1, "threads_450-s1"),
]


@pytest.mark.parametrize("path,seed", [(p, s) for p, s, _ in BOARD],
                         ids=[i for _, _, i in BOARD])
def test_board_accepted_run_passes(path, seed):
    if not path.is_dir():
        pytest.skip(f"board run absent: {path}")
    verdicts = cg_checks.judge(path, seed)
    assert not fails(verdicts), {k: verdicts[k] for k in fails(verdicts)}


def test_board_smoke_matches_twin(runs):
    path = HOME / "lab-runs/cg05/smoke-s1/output/output/s1"
    if not path.is_dir():
        pytest.skip(f"board run absent: {path}")
    twin = cg_checks.judge(runs["smoke"], 1)
    board = cg_checks.judge(path, 1)
    assert {k: v.status for k, v in board.items()} == {k: v.status for k, v in twin.items()}

def _remove_tx_line(out: Path, want_event: str, seed: int = 1):
    plan = draw(seed, 1)
    target = next(a.n for _, op, a in plan.requests() if op.event == want_event)
    removed = 0
    for node in NODES:
        path = out / f"{node}.log"
        lines = path.read_text().splitlines()
        keep = []
        for line in lines:
            p = parsed(line)
            if p and p[1] == "TX" and int(p[2].get("n", "-1")) == target and node in ("scada", "panel"):
                removed += 1
                continue
            keep.append(line)
        path.write_text("\n".join(keep) + "\n")
    assert removed == 1, (want_event, target, removed)
    return target


def test_damage_j_never_sent_normal_charged_to_own_answer(runs, tmp_path):
    out = copy_logs(runs["poll_200"], tmp_path)
    n = _remove_tx_line(out, "mixed")
    verdicts = cg_checks.judge(out, 1)
    assert fails(verdicts) == {"own-answer"}, {k: verdicts[k] for k in fails(verdicts)}
    assert f"n={n} mixed: never sent: the client was held up" in verdicts["own-answer"].why


def test_damage_k_never_sent_dead_charged_to_no_answer(runs, tmp_path):
    out = copy_logs(runs["poll_200"], tmp_path)
    n = _remove_tx_line(out, "silent")
    verdicts = cg_checks.judge(out, 1)
    assert fails(verdicts) == {"no-answer"}, {k: verdicts[k] for k in fails(verdicts)}
    assert f"n={n} silent: never sent: the client was held up" in verdicts["no-answer"].why
