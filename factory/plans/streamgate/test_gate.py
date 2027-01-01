"""Tests of the host model of StreamGate."""
import struct

import pytest

import gate

SEEDS = tuple(range(1, 21))


# --- pure functions: known answers worked by hand ---------------------------------------------
def test_crc32_known_answer():
    assert gate.crc32_ieee(b"123456789") == 0xCBF43926
    assert gate.crc32_ieee(b"") == 0


def test_record_round_trip_and_spoiled_records():
    raw = gate.build_record(2, 7, 123456, bytes(range(32)))
    assert len(raw) == 48
    rec, why = gate.parse_datagram(raw)
    assert why is None and rec["source"] == 2 and rec["number"] == 7
    assert gate.check_datagram(raw) is True
    bad_crc = bytearray(raw)
    bad_crc[20] ^= 0x5A
    assert gate.parse_datagram(bytes(bad_crc)) == (None, "crc")
    bad_ver = bytearray(raw)
    bad_ver[2] = 2
    bad_ver[44:48] = struct.pack(">I", gate.crc32_ieee(bytes(bad_ver[:44])))
    assert gate.parse_datagram(bytes(bad_ver)) == (None, "version")
    assert gate.parse_datagram(raw[:47]) == (None, "length")
    assert gate.parse_datagram(raw + b"\x00") == (None, "length")
    bad_src = bytearray(raw)
    bad_src[3] = 5
    bad_src[44:48] = struct.pack(">I", gate.crc32_ieee(bytes(bad_src[:44])))
    assert gate.parse_datagram(bytes(bad_src)) == (None, "source")


def test_frames_and_incremental_parser_fed_1_to_n_bytes():
    raw = gate.build_record(1, 1, 0, b"x" * 32)
    frames = (gate.data_frame(raw) + gate.lost_frame(5) +
              gate.hello_frame(0b1010) + gate.ping_frame())
    assert len(gate.data_frame(raw)) == 47 and len(gate.lost_frame(5)) == 7
    p = gate.StreamParser()
    out = []
    for b in frames:
        out.extend(p.feed(bytes([b])))
    assert [f[0] for f in out] == [1, 2, 16, 17]
    assert out[0][1] == raw[:44]
    assert struct.unpack(">I", out[1][1])[0] == 5
    assert out[2][1] == b"\x0a"
    assert p.finish() == 0
    # 2 and 3 bytes at a time give the same frames
    for n in (2, 3, 7, 100):
        p = gate.StreamParser()
        got = []
        for i in range(0, len(frames), n):
            got.extend(p.feed(frames[i:i + n]))
        assert [(f[0], f[1]) for f in got] == [(f[0], f[1]) for f in out]
    assert len(gate.valid_server_frame(gate.data_frame(raw))) == 2
    assert gate.valid_server_frame(b"\x00\x06\x01" + b"x" * 4) is None


def test_repeat_filter_and_bounded_queue():
    f = gate.RepeatFilter()
    assert f.add(1, 1) is True and f.add(1, 1) is False
    assert f.add(2, 1) is True and f.add(1, 2) is True
    f.reset()
    assert f.add(1, 1) is True
    q = gate.RecordQueue(4)
    dropped = [q.push(i) for i in range(6)]
    assert dropped == [None, None, None, None, 0, 1]
    assert q.dropped == 2 and list(q.items) == [2, 3, 4, 5]
    assert q.pop() == 2 and len(q) == 3


# --- calibration: the numbers the twin measured (brief CALIBRATION) ----------------------------
def _calibration_pair(sim, port):
    listen = sim.make_listen()
    return listen


def test_calibration_client_reads_1248_then_stops_takes_5344_last_16():
    sim = gate.Sim(None, level=0, seed=0, end_us=5_000_000)
    listen = sim.make_listen()
    result = {}

    def server():
        srv = yield from listen.accept(nonblock=False)
        chunk = b"S" * 48
        total = 0
        last = 0
        calls = 0
        while True:
            ret = yield from srv.send(chunk, 0x40)
            if ret > 0:
                total += ret
                last = ret
                calls += 1
                yield from sim.sleep(500)
            else:
                result["total"] = total
                result["last"] = last
                result["calls"] = calls
                sim.finish()
                return

    def client():
        cli = sim.make_client_sock(41000)
        ok = yield from cli.connect(502)
        assert ok
        got = 0
        while got < 1248:
            data = yield from cli.recv(1248 - got, 0x40)
            if data is None:
                yield from sim.poll([(cli, gate.POLLIN)], 100)
            elif data:
                got += len(data)
        # the application reads 26 records (1248 bytes) and then stops reading

    sim.spawn(server())
    sim.spawn(client())
    sim.run()
    assert result["total"] == 5344
    assert result["last"] == 16
    assert result["calls"] == 112


def test_calibration_blocking_send_in_one_loop_gives_other_client_gap_10s():
    sim = gate.Sim(None, level=0, seed=0, end_us=20_000_000)
    listen = sim.make_listen()
    fast = sim.make_client_sock(41001)
    slow = sim.make_client_sock(41002)
    fast_recv_times = []
    done = {}

    def send_whole(sock, data):
        off = 0
        while off < len(data):
            ret = yield from sock.send(data[off:], 0)
            if ret > 0:
                off += ret
            else:
                return ret, sock.errno
        return len(data), 0

    def fast_client():
        ok = yield from fast.connect(502)
        assert ok
        buf = 0
        while True:
            data = yield from fast.recv(4096, 0x40)
            if data is None:
                yield from sim.poll([(fast, gate.POLLIN)], 20)
                continue
            if data == b"":
                return
            buf += len(data)
            while buf >= 48:
                buf -= 48
                fast_recv_times.append(sim.now)

    def slow_client():
        ok = yield from slow.connect(502)
        assert ok
        # never reads

    def server():
        s1 = yield from listen.accept(nonblock=False)
        s2 = yield from listen.accept(nonblock=False)
        # accept order is connection order (fast first)
        srv_fast, srv_slow = s1, s2
        next_t = 0
        for k in range(150):
            if sim.now < next_t:
                yield from sim.sleep(next_t - sim.now)
            chunk = b"B" * 48
            yield from send_whole(srv_fast, chunk)
            if not srv_slow.closed:
                ret, err = yield from send_whole(srv_slow, chunk)
                if ret < 0:
                    done["slow_errno"] = err
                    yield from srv_slow.close()
            next_t += 20_000
        yield from sim.sleep(100_000)
        sim.finish()

    sim.spawn(server())
    sim.spawn(fast_client())
    sim.spawn(slow_client())
    sim.run()
    gaps = [b - a for a, b in zip(fast_recv_times, fast_recv_times[1:])]
    assert gaps and max(gaps) == 10_000_000
    assert done.get("slow_errno") == gate.ENOBUFS


def test_calibration_seven_connections_without_close_six_served():
    sim = gate.Sim(None, level=0, seed=0, end_us=500_000)
    listen = sim.make_listen()
    ok_results = []

    def server():
        while True:
            sock = yield from listen.accept(nonblock=False)
            # keep every accepted socket open: it consumes a network context

    def client(i):
        sock = sim.make_client_sock(41100 + i)
        ok = yield from sock.connect(502)
        ok_results.append(ok)

    sim.spawn(server())
    for i in range(7):
        sim.spawn(client(i))
    sim.run()
    assert ok_results[:6] == [True] * 6
    assert ok_results[6] is False
    assert sum(ok_results) == 6


# --- rows: every mutant and red-team row fails its named checks on seeds 1..20 ---------------
# (checks failing on every seed, checks failing on some seeds); every other check passes.
ROWS = {
    1: {
        "no_dup_filter": ("bad-records complete", "latency"),
        "dup_filter_one_deep": ("bad-records complete", "latency"),
        "dup_filter_reset_reconnect": ("bad-records", "complete latency"),
        "dup_filter_by_number": ("complete", "framing reconnect"),
        "parser_one_frame_per_recv": ("complete framing reconnect selection", ""),
        "mask_ignored": ("selection", ""),
        "mask_inverted": ("complete selection", ""),
        "bad_crc_ignored": ("bad-records", ""),
        "bad_version_ignored": ("bad-records", ""),
        "bad_length_ignored": ("bad-records", ""),
        "data_includes_crc": ("bad-records complete framing latency reconnect selection", ""),
        "length_little_endian": ("bad-records complete framing latency reconnect selection", ""),
        "socket_not_closed_on_eof": ("complete framing reconnect", ""),
        "looks_every_100ms": ("latency", "complete selection"),
        "subscribed_before_hello": ("selection", ""),
        "lost_for_everything": ("bad-records complete latency reconnect selection", ""),
        "data_from_last": ("complete", "selection"),
        "answer_one_client_only": ("complete framing reconnect", ""),
        "replay_same_plan": ("bad-records complete latency selection", ""),
    },
    2: {
        "send_short_as_all": ("bad-records catch-up complete framing loss-report", ""),
        "blocking_send_one_loop": ("catch-up complete framing full loss-report "
                                   "reconnect silent", "latency"),
        "partial_record_dropped": ("bad-records catch-up complete framing loss-report", ""),
        "lost_before_older": ("catch-up loss-report", ""),
        "lost_count_wrong": ("loss-report", ""),
        "lost_never_sent": ("catch-up complete loss-report", ""),
        "queue_unbounded": ("catch-up", ""),
        "queue_drop_newest": ("catch-up", ""),
        "queue_depth_8": ("catch-up", ""),
        "close_slow_client": ("catch-up complete framing loss-report", ""),
        "silent_by_keepalive": ("complete framing full reconnect silent", ""),
        "silent_too_early": ("full silent", ""),
        "serve_fifth": ("full", ""),
        "mask_after_count": ("loss-report", ""),
        "looks_every_100ms": ("catch-up latency loss-report",
                              "complete selection"),
        "lost_for_everything": ("bad-records catch-up complete full latency reconnect "
                                "selection", "loss-report"),
        "data_from_last": ("catch-up complete loss-report", "selection"),
        "answer_slow_only": ("complete framing full latency loss-report reconnect", ""),
        "replay_same_plan": ("bad-records catch-up complete latency loss-report", "selection"),
    },
}
CASES = [(level, name) for level in ROWS for name in ROWS[level]]


def test_rows_cover_every_mutant_and_red_team():
    for level in (1, 2):
        assert set(ROWS[level]) == set(gate.MUTANTS[level]) | set(gate.RED_TEAM[level])
        assert all(always for always, _ in ROWS[level].values())
    assert len(gate.MUTANTS[1]) >= 12 and len(gate.MUTANTS[2]) >= 14
    assert len(gate.ALTERNATIVES[1]) >= 3 and len(gate.ALTERNATIVES[2]) >= 3
    assert len(gate.RED_TEAM[1]) >= 3 and len(gate.RED_TEAM[2]) >= 3


def test_one_fault_turns_one_check_red():
    """A wrong source, or a spoiled record passed on, is one check's and no other's."""
    for name, check in (("mask_ignored", "selection"), ("bad_crc_ignored", "bad-records"),
                        ("bad_version_ignored", "bad-records"), ("bad_length_ignored", "bad-records")):
        for seed in SEEDS:
            plan = gate.draw(1, seed)
            assert gate.failed(gate.fly(plan, gate.policies(1)[name]), plan) == {check}, (seed, name)


@pytest.mark.parametrize("level,name", CASES)
def test_row_fails_its_checks(level, name):
    always, sometimes = (frozenset(x.split()) for x in ROWS[level][name])
    for seed in SEEDS:
        plan = gate.draw(level, seed)
        cap, pl = gate.fly(plan, gate.policies(level)[name])
        got = gate.failed((cap, pl), plan)
        assert always <= got <= always | sometimes, (seed, name, got)


# --- accepted alternatives, range ends, and range ends together -------------------------------
@pytest.mark.parametrize("level", (1, 2))
def test_reference_and_alternatives_pass(level):
    for seed in SEEDS:
        plan = gate.draw(level, seed)
        for name in ["reference"] + list(gate.ALTERNATIVES[level]):
            cap, pl = gate.fly(plan, gate.policies(level)[name])
            got = gate.failed((cap, pl), plan)
            assert not got, (seed, name, got)
            assert not any(e[0] == "TASKERR" for e in cap + pl), (seed, name)


@pytest.mark.parametrize("level", (1, 2))
def test_optional_records_are_a_minority_of_a_long_connection(level):
    # F1 makes records within REACT_US of every HELLO completion and before a close optional;
    # a 0.95 s connection with a mask change has two HELLO windows, so the worst share can
    # reach 3 of 7 on a low-mask connection (subscribed 60 to 170 ms after its connect); the mean
    # stays well below a quarter.
    shares = []
    for seed in SEEDS:
        plan = gate.draw(level, seed)
        cap, pl = gate.fly(plan, gate.policies(level)["reference"])
        for row in gate.optional_stats(cap, pl, plan, min_duration_us=900_000):
            shares.append(row["share"])
    assert max(shares) < 0.45, max(shares)
    assert sum(shares) / len(shares) < 0.25, sum(shares) / len(shares)


def test_evaluate_ignores_taskerr():
    plan = gate.draw(1, 1)
    cap, pl = gate.fly(plan, gate.policies(1)["reference"])
    base = gate.evaluate(cap, pl, plan)
    cap2 = list(cap) + [("TASKERR", 1, "RuntimeError", "not a capture line")]
    pl2 = list(pl) + [("TASKERR", 1, "RuntimeError", "not a log line")]
    assert gate.evaluate(cap2, pl2, plan) == base


def test_range_ends_and_two_ends_together_pass():
    # queue depth 16 and 64, loop on events or looking every 40 ms, silent close at
    # 3.0 s in whole milliseconds or 3.9 s -- 30 seeds a level
    ends = [(depth, loop, order, thr, ms)
            for depth in (16, 64)
            for loop, order in (("poll", "udp"), ("look40", "udp"))
            for thr, ms in ((3_000_000, True), (3_900_000, False))]
    for level in (1, 2):
        for depth, loop, order, thr, ms in ends:
            pol = gate.Policy(name="range", depth=depth, loop=loop, order=order,
                              silent_threshold_us=thr, silent_whole_ms=ms)
            for seed in range(1, 31):
                plan = gate.draw(level, seed)
                cap, pl = gate.fly(plan, pol)
                got = gate.failed((cap, pl), plan)
                assert not got, (level, depth, loop, order, thr, ms, seed, got)


@pytest.mark.parametrize("level", (1, 2))
def test_do_nothing_fails_every_check_but_completion(level):
    for seed in SEEDS:
        plan = gate.draw(level, seed)
        cap, pl = gate.fly(plan, gate.policies(level)["silent"])
        got = gate.failed((cap, pl), plan)
        assert got == frozenset(gate.CHECKS[level]) - {"run-completes"}, seed


# --- the plan's distances, the receive pool and the looks ------------------------------------
@pytest.mark.parametrize("level", (1, 2))
def test_the_plan_keeps_its_distances(level):
    for seed in range(1, 1001):
        plan = gate.draw(level, seed)
        by = {c.cid: c for c in plan.conns}
        old, new = (by["c0_3"], by["c0_4"]) if level == 1 else (by["tr3"], by["tr4"])
        t_orig, src, _ = plan.special_boundary
        at = [e for e in plan.sensor_events if e.t == t_orig and e.src == src and e.kind == "good"]
        repeat = next(e for e in plan.sensor_events if e.kind == "dup"
                      and e.t - t_orig >= 185_000 and e.raw in [o.raw for o in at])
        orig = next(o for o in at if o.raw == repeat.raw)
        hello = new.hellos[0]
        assert hello[2] == 0 and not new.glued, seed
        assert orig.t - old.close_us >= gate.REACT_US, seed
        assert new.connect_us - orig.t >= gate.REACT_US, seed
        assert repeat.t - (hello[0] + gate.NET_DELAY_US) >= gate.REACT_US, seed
        assert repeat.t - orig.t <= gate.DUP_MAX_DELAY_US, seed
        for c in plan.conns:
            assert 60_000 <= c.hellos[0][0] - c.connect_us <= 150_000, (seed, c.cid)
            assert not set(h[0] for h in c.hellos) & set(c.glued), (seed, c.cid)
        slots = [sorted((c for c in plan.conns if c.cid.startswith(p)), key=lambda c: c.connect_us)
                 for p in (("c0_", "c1_") if level == 1 else ("tr",))]
        for slot in slots:
            for a, b in zip(slot, slot[1:]):
                assert b.connect_us - a.close_us >= 200_000, (seed, b.cid)


def test_every_transient_is_owed_a_record():
    """Open for 0.53 s only: a record must fall clear of both its HELLO and its close."""
    for seed in range(1, 1001):
        plan = gate.draw(2, seed)
        for c in (c for c in plan.conns if c.role == "transient"):
            t, _, split, _ = c.hellos[0]
            assert t + split - c.connect_us <= 250_000, (seed, c.cid)
            lo = t + split + gate.NET_DELAY_US + gate.REACT_US
            assert any(e.kind == "good" and lo < e.t < c.close_us - gate.REACT_US
                       and c.mask >> (e.src - 1) & 1 for e in plan.sensor_events), (seed, c.cid)


def test_a_full_pool_loses_datagrams_and_delays_a_segment_200ms():
    sim = gate.Sim(None, level=0, seed=0, end_us=1_000_000)
    udp = sim.make_udp_server()
    listen = sim.make_listen()
    cli = sim.make_client_sock(41000)
    got = {}
    for i in range(20):
        sim.schedule(10_000 + i * 1000, lambda i=i: sim.sensor_send(sim.now, bytes([i]), 1, i, "good"))

    def server():
        srv = yield from listen.accept(nonblock=False)
        yield from sim.sleep(100_000)
        got["udp"] = 0
        while (yield from udp.recvfrom(64, True)) is not None:
            got["udp"] += 1
        yield from sim.poll([(srv, gate.POLLIN)], 1000)
        got["at"] = sim.now

    def client():
        yield from cli.connect(502)
        yield from sim.sleep(50_000)
        yield from cli.send(b"x", 0x40)

    sim.spawn(server())
    sim.spawn(client())
    sim.run()
    assert got["udp"] == gate.RX_POOL == 14
    assert got["at"] == 100_000 + gate.RETRY_US
    assert sim.stats["pool_peak"] == 14


@pytest.mark.parametrize("level", (1, 2))
def test_accepted_designs_keep_the_pool_half_empty(level):
    for seed in SEEDS:
        plan = gate.draw(level, seed)
        for name in ["reference"] + list(gate.ALTERNATIVES[level]):
            stats = {}
            gate.fly(plan, gate.policies(level)[name], stats)
            assert stats["pool_peak"] <= 7, (seed, name, stats["pool_peak"])


# --- the validator: trusted lines absent is void, a missing answer is a failure ---------------
@pytest.mark.parametrize("source,kind", [
    ("cap", "MODEL"), ("cap", "END"), ("cap", "STAMP"), ("cap", "UDP"),
    ("log", "MODEL"), ("log", "END"), ("log", "STAMP"), ("log", "SENSOR"),
    ("log", "CONNECT"), ("log", "CONNECT_RESULT"),
])
def test_a_capture_or_log_without_the_trusted_lines_is_void(source, kind):
    plan = gate.draw(1, 1)
    cap, pl = gate.fly(plan, gate.policies(1)["reference"])
    target = cap if source == "cap" else pl
    if kind == "STAMP":
        target = [e for e in target if e[0] != kind]
    else:
        k = next(i for i, e in enumerate(target) if e[0] == kind)
        target = list(target)
        del target[k]
    if source == "cap":
        with pytest.raises(gate.Void):
            gate.evaluate(target, pl, plan)
    else:
        with pytest.raises(gate.Void):
            gate.evaluate(cap, target, plan)


def test_a_headless_run_is_void():
    plan = gate.draw(1, 1)
    with pytest.raises(gate.Void):
        gate.evaluate([], [], plan)


def test_an_answer_the_firmware_owes_is_a_failure_not_void():
    plan = gate.draw(1, 1)
    cap, pl = gate.fly(plan, gate.policies(1)["reference"])
    port = next(s.port for s in plan.conns if s.cid == "c0_0")
    cap2 = [e for e in cap
            if not (e[0] == "TCP" and e[2] == "sp" and e[4] == port)]
    got = gate.failed((cap2, pl), plan)
    assert "complete" in got


def test_a_missing_close_is_a_failure_not_void():
    plan = gate.draw(2, 1)
    cap, pl = gate.fly(plan, gate.policies(2)["reference"])
    port = next(s.port for s in plan.conns if s.role == "silent")
    cap2 = [e for e in cap if not (e[0] == "TCP" and e[2] == "sp" and e[4] == port
                                   and e[5] in ("FA", "RA"))]
    got = gate.failed((cap2, pl), plan)
    assert "silent" in got


# --- reasons name a time; margins of the reference -------------------------------------------
def test_every_failed_check_names_a_time():
    import re
    for level in (1, 2):
        plan = gate.draw(level, 1)
        for name in ("send_short_as_all", "blocking_send_one_loop", "silent_too_early"
                     if level == 2 else "mask_ignored"):
            if name not in gate.policies(level):
                continue
            cap, pl = gate.fly(plan, gate.policies(level)[name])
            for check, why in gate.evaluate(cap, pl, plan).items():
                if why:
                    assert re.search(r"\d+\.\d{6} s", why), (level, name, check, why)


def _room(value, limit, sense):
    return (limit - value if sense == "max" else value - limit) / limit


def test_the_reference_keeps_a_quarter_of_the_timed_limits():
    for level in (1, 2):
        for seed in SEEDS:
            plan = gate.draw(level, seed)
            cap, pl = gate.fly(plan, gate.policies(level)["reference"])
            numbers = {}
            why = gate.evaluate(cap, pl, plan, numbers)
            assert not any(why.values()), (seed, why)
            for name, row in numbers.items():
                if "silent" in name:
                    continue
                if "records old" in name:
                    continue
                assert _room(*row) >= 0.25, (seed, name, row)
