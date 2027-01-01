#!/usr/bin/env python3
"""StreamGate probe suite: build the firmware and fly the runs of one pod.

Usage inside the base image (upload directory at /work/p):
    python3 /work/p/suite.py podA|podB|podC
"""
import json
import struct
import subprocess
import sys
from pathlib import Path

WORK = Path("/work/p")
OUT = Path("/workspace/output")
BUILD = Path("/workspace/build")
FW = OUT / "fw"
PLANS = OUT / "plans"
FIXED = WORK / "fixed-link.overlay"


def write_plan(name, end_us, period_us, start_us, clients, sensor_mode=0, bursts=()):
    hdr = struct.pack("<4s9I", b"SGP1", 1, end_us, period_us, start_us, len(clients),
                      sensor_mode, len(bursts), 0, 0)
    bt = [0] * 16
    bc = [0] * 16
    for i, (t, n) in enumerate(bursts):
        bt[i] = int(t)
        bc[i] = int(n)
    body = struct.pack("<16I", *bt) + struct.pack("<16I", *bc)
    for c in list(clients) + [{}] * (4 - len(clients)):
        fields = [int(c.get(k, 0)) for k in
                  ("connect_us", "mode", "period_us", "stop_us", "resume_us", "reconnect_us",
                   "ping_us")]
        fields.append(0)
        body += struct.pack("<8I", *fields)
    blob = hdr + body
    assert len(blob) == 296, len(blob)
    PLANS.mkdir(parents=True, exist_ok=True)
    p = PLANS / f"{name}.bin"
    p.write_bytes(blob)
    return p


def build(tag, src, defines=(), mac="mac.overlay"):
    d = BUILD / tag
    cmd = ["west", "build", "-p", "always", "-b", "stm32f746g_disco", "-d", str(d),
           str(src), "--", f"-DEXTRA_DTC_OVERLAY_FILE={FIXED};{src / mac}"]
    cmd += [f"-D{k}" for k in defines]
    FW.mkdir(parents=True, exist_ok=True)
    log = FW / f"build-{tag}.log"
    with log.open("w") as f:
        rc = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT).returncode
    if rc != 0:
        print(f"BUILDFAIL {tag} rc={rc}")
        print("\n".join(log.read_text(errors="replace").splitlines()[-25:]))
        sys.exit(1)
    elf = d / "zephyr" / "zephyr.elf"
    cfg = d / "zephyr" / ".config"
    if cfg.exists():
        (FW / f"{tag}.config").write_text(cfg.read_text(errors="replace"))
    print(f"BUILDOk {tag} elf_bytes={elf.stat().st_size}")


def run(name, fw_s, duration, plan, events="", fw_c="", plan_c=""):
    cmd = ["python3", str(WORK / "run.py"), name, "--fw-s", str(BUILD / fw_s),
           "--fw-p", str(BUILD / "p"), "--plan", str(plan),
           "--duration", f"{duration:.6f}", "--out", str(OUT),
           "--cpu-budget", "220", "--timeout", f"{max(duration * 5 + 120, 420):.0f}"]
    if events:
        cmd += ["--events", events]
    if fw_c:
        cmd += ["--fw-c", str(BUILD / fw_c), "--plan-c", str(plan_c)]
    print(f"RUN {name} fw_s={fw_s} dur={duration:.3f} plan={plan.name} events={events or '-'}",
          flush=True)
    rc = subprocess.run(cmd).returncode
    print(f"ENDRC {name} rc={rc}", flush=True)


def phase_plan(name, phase_us, n_clients=2):
    end_us = 21000000 + phase_us
    clients = []
    for i in range(n_clients):
        if i == 0:
            clients.append({"connect_us": 200000 + phase_us, "mode": 0})
        else:
            clients.append({"connect_us": 200000 + phase_us, "mode": 2,
                            "stop_us": 1000000 + phase_us})
    return write_plan(name, end_us, 20000, 500000 + phase_us, clients)


def q1_plan(name, n_clients):
    clients = [{"connect_us": 200000 + i * 1000, "mode": 0} for i in range(n_clients)]
    return write_plan(name, 30000000, 20000, 500000, clients)


def q8_plan(name, phase_us=0):
    clients = [
        {"connect_us": 200000, "mode": 0},
        {"connect_us": 210000, "mode": 2, "stop_us": 1000000},
        {"connect_us": 220000, "mode": 4, "stop_us": 3000000, "resume_us": 4000000},
    ]
    bursts = [(2000000 + phase_us, 4), (5010000 + phase_us, 8), (7010000 + phase_us, 16)]
    return write_plan(name, 10000000, 20000, 500000, clients, bursts=bursts)


def pod_a():
    build("s_poll", WORK / "fw/s", ("SG_DESIGN=0",))
    build("p", WORK / "fw/p")
    run("smoke_poll", "s_poll", 3.3, write_plan(
        "smoke_poll", 3000000, 20000, 500000, [{"connect_us": 200000, "mode": 0}]))
    for n in (1, 2, 3):
        run(f"q1_{n}c", "s_poll", 30.3, q1_plan(f"q1_{n}c", n))
    for ph in (0, 7000, 13000):
        p = phase_plan(f"q4_dpoll_ph{ph}", ph)
        dur = (21000000 + ph + 300000) / 1e6
        run(f"q4_dpoll_ph{ph}", "s_poll", dur, p)
    p = q8_plan("q8_a")
    run("q8_a", "s_poll", 10.3, p)
    run("q8_b", "s_poll", 10.3, p)


def pod_b():
    build("s_thread", WORK / "fw/s", ("SG_DESIGN=1",))
    build("s_block", WORK / "fw/s", ("SG_DESIGN=2",))
    build("s_short", WORK / "fw/s", ("SG_DESIGN=3",))
    build("p", WORK / "fw/p")
    for tag, fw in (("dthread", "s_thread"), ("wblock", "s_block"), ("wshort", "s_short")):
        for ph in (0, 7000, 13000):
            p = phase_plan(f"q4_{tag}_ph{ph}", ph)
            dur = (21000000 + ph + 300000) / 1e6
            run(f"q4_{tag}_ph{ph}", fw, dur, p)
    # second pod: Q8 repeat, Q6, Q5, Q7
    build("s_poll", WORK / "fw/s", ("SG_DESIGN=0",))
    build("s_poll_ka", WORK / "fw/s",
          ("SG_DESIGN=0", "SG_KEEPALIVE=1", "EXTRA_CONF_FILE=/work/p/fw/s/ka.conf"))
    build("s_poll_kd", WORK / "fw/s", ("SG_DESIGN=0", "SG_KEEP_DEAD=1"))
    build("s_poll_big", WORK / "fw/s",
          ("SG_DESIGN=0", "EXTRA_CONF_FILE=/work/p/fw/s/rxbig.conf"))
    run("q8_c", "s_poll", 10.3, q8_plan("q8_c"))
    # Q6: bursts 1, 4, 8, 16, 32
    burst_sched = [(1000000, 1), (2000000, 4), (3000000, 8), (4000000, 16), (5000000, 32)]
    clients = [{"connect_us": 200000, "mode": 0}]
    pb = write_plan("q6_burst", 6000000, 20000, 500000, clients, sensor_mode=1, bursts=burst_sched)
    run("q6_burst", "s_poll", 6.4, pb)
    run("q6_burst_big", "s_poll_big", 6.4, pb)
    # Q5 streaming vanish: P link cut at 2.0 s, restored 15.0 s; P opens a new connection at 16.0 s
    clients = [{"connect_us": 200000, "mode": 4, "stop_us": 2500000, "resume_us": 16000000}]
    pv = write_plan("q5_vanish_stream", 21000000, 20000, 500000, clients)
    run("q5_vanish_stream", "s_poll", 21.3, pv, events="2.0:disconnect_p;15.0:connect_p")
    # repeated run in same pod for Q5/Q2 repeat check (second copy of vanish stream)
    run("q5_vanish_stream_rep", "s_poll", 21.3, pv, events="2.0:disconnect_p;15.0:connect_p")
    # Q5 idle vanish, default keepalive off
    clients = [{"connect_us": 200000, "mode": 0}]
    pi = write_plan("q5_idle", 12000000, 20000, 500000, clients, sensor_mode=1)
    run("q5_idle", "s_poll", 12.3, pi, events="2.0:disconnect_p;10.0:connect_p")
    run("q5_idle_ka", "s_poll_ka", 12.3, pi, events="2.0:disconnect_p;10.0:connect_p")
    # Q5 pool exhaustion: S never closes, P opens/closes a connection every 300 ms
    clients = [{"connect_us": 200000, "mode": 8, "period_us": 300000}]
    pp = write_plan("q5_pool", 10000000, 20000, 500000, clients, sensor_mode=1)
    run("q5_pool", "s_poll_kd", 10.3, pp)
    # Q7 reset S at 6.0 s, P clients ping every 500 ms and reconnect every 100 ms
    clients = [{"connect_us": 200000 + i * 5000, "mode": 0, "ping_us": 500000,
                "reconnect_us": 100000} for i in range(2)]
    p7 = write_plan("q7_reset", 12000000, 20000, 500000, clients)
    run("q7_reset", "s_poll", 12.3, p7, events="6.0:reset_s")


def pod_c():
    build("s_poll", WORK / "fw/s", ("SG_DESIGN=0",))
    build("s_poll_ka", WORK / "fw/s",
          ("SG_DESIGN=0", "SG_KEEPALIVE=1", "EXTRA_CONF_FILE=/work/p/fw/s/ka.conf"))
    build("p", WORK / "fw/p")
    build("p_c", WORK / "fw/p", (), "mac_c.overlay")
    # Q7: S restart with reset macro registered
    clients = [{"connect_us": 200000 + i * 5000, "mode": 0, "ping_us": 500000,
                "reconnect_us": 100000} for i in range(2)]
    p7 = write_plan("q7_reset2", 12000000, 20000, 500000, clients)
    run("q7_reset2", "s_poll", 12.3, p7, events="6.0:reset_s")
    # Q5: client vanishes without FIN; third machine C keeps sensors streaming
    pc = write_plan("q5_c_sensors", 36000000, 20000, 500000, [], sensor_mode=0)
    pp = write_plan("q5_p_clients", 36000000, 20000, 500000,
                    [{"connect_us": 200000, "mode": 4, "stop_us": 2500000,
                      "resume_us": 33000000}], sensor_mode=1)
    run("q5_vanish3", "s_poll", 36.3, pp, events="2.0:disconnect_p;32.0:connect_p",
        fw_c="p_c", plan_c=pc)
    pc2 = write_plan("q5_c_sensors_ka", 15000000, 20000, 500000, [], sensor_mode=0)
    pp2 = write_plan("q5_p_clients_ka", 15000000, 20000, 500000,
                     [{"connect_us": 200000, "mode": 4, "stop_us": 2500000,
                       "resume_us": 13000000}], sensor_mode=1)
    run("q5_vanish3_ka", "s_poll_ka", 15.3, pp2, events="2.0:disconnect_p;12.0:connect_p",
        fw_c="p_c", plan_c=pc2)
    # Q5: normal S frees slots when clients close and reconnect
    pn = write_plan("q5_pool_norm", 5000000, 20000, 500000,
                    [{"connect_us": 200000, "mode": 8, "period_us": 300000}], sensor_mode=1)
    run("q5_pool_norm", "s_poll", 5.3, pn)


def pod_d():
    build("s_poll", WORK / "fw/s", ("SG_DESIGN=0",))
    build("s_poll_ka", WORK / "fw/s",
          ("SG_DESIGN=0", "SG_KEEPALIVE=1", "EXTRA_CONF_FILE=/work/p/fw/s/ka.conf"))
    build("p", WORK / "fw/p")
    build("p_c", WORK / "fw/p", (), "mac_c.overlay")
    pc = write_plan("q5_c_sensors", 36000000, 20000, 500000, [], sensor_mode=0)
    pp = write_plan("q5_p_clients", 36000000, 20000, 500000,
                    [{"connect_us": 200000, "mode": 4, "stop_us": 2500000,
                      "resume_us": 33000000}], sensor_mode=1)
    run("q5_vanish3", "s_poll", 36.3, pp, events="2.0:disconnect_p;32.0:connect_p",
        fw_c="p_c", plan_c=pc)
    pc2 = write_plan("q5_c_sensors_ka", 15000000, 20000, 500000, [], sensor_mode=0)
    pp2 = write_plan("q5_p_clients_ka", 15000000, 20000, 500000,
                     [{"connect_us": 200000, "mode": 4, "stop_us": 2500000,
                       "resume_us": 13000000}], sensor_mode=1)
    run("q5_vanish3_ka", "s_poll_ka", 15.3, pp2, events="2.0:disconnect_p;12.0:connect_p",
        fw_c="p_c", plan_c=pc2)


def pod_e():
    build("s_poll", WORK / "fw/s", ("SG_DESIGN=0",))
    build("s_short", WORK / "fw/s", ("SG_DESIGN=3",))
    build("p", WORK / "fw/p")
    clients = [
        {"connect_us": 200000, "mode": 0},
        {"connect_us": 210000, "mode": 3, "stop_us": 1000000, "resume_us": 5000000},
    ]
    pe = write_plan("q3_resume", 8000000, 20000, 500000, clients)
    run("q3_resume_dpoll", "s_poll", 8.3, pe)
    run("q3_resume_wshort", "s_short", 8.3, pe)


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    {"podA": pod_a, "podB": pod_b, "podC": pod_c, "podD": pod_d, "podE": pod_e}[which]()
    print(f"SUITE_DONE {which}")


if __name__ == "__main__":
    main()
