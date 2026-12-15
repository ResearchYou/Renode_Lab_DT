from __future__ import annotations

import json
from pathlib import Path

import analyze


def line(node: int, t: int, event: str, *pairs: str) -> str:
    return " ".join([f"N{node}", f"t={t}", event, *pairs])


def write_run(results: Path, name: str, logs: dict[str, list[str]], wall_s: int = 5, extra: str = "") -> Path:
    run_dir = results / name / "run0"
    run_dir.mkdir(parents=True)
    for node, lines in logs.items():
        (run_dir / f"uart-{node}.log").write_text("\n".join(lines) + "\n")
    (run_dir / "wall_s").write_text(f"{wall_s}\n")
    (run_dir / "time.txt").write_text(extra)
    return run_dir


def e1_payload(send_t: int, seq: int) -> str:
    """The firmware stamps an 8-byte virtual send time, then a 4-byte sequence.

    Only an 8-byte payload fits a CAN frame; the analyser reads the sequence at offset 4 and
    the rest of the send time from offset 0, so a round test value such as 500 gives 0 there."""
    return (send_t.to_bytes(8, "little") + seq.to_bytes(4, "little")).hex()


def e1_frame(send_t: int, seq: int) -> str:
    """RX payload the way the node reads it: the analyser's u32_at(0)/u32_at(4) words."""
    return (send_t.to_bytes(4, "little") + seq.to_bytes(4, "little")).hex()


def test_parse_line_reads_ids_as_hex_even_unpadded() -> None:
    # the node prints ids with %03x: "4ff" is 0x4ff, "100" is 0x100, "18ff50e5" is extended
    # the gateway prints ids in hex: "4ff" is 0x4ff, "100" is 0x100
    assert analyze.parse_line(line(2, 1500, "RX", "id=4ff", "dlc=8"))["id"] == 0x4FF
    assert analyze.parse_line(line(2, 1500, "TX", "id=18ff50e5"))["id"] == 0x18FF50E5


def test_parse_line_keeps_payload_and_names_as_text() -> None:
    event = analyze.parse_line(line(0, 10, "START", "name=can1", "ready=1", "data=1a2b"))

    assert event is not None
    assert event["name"] == "can1"
    assert event["ready"] == 1
    assert event["data"] == "1a2b"


def test_parse_line_reads_the_count_line(tmp_path: Path) -> None:
    write_run(tmp_path, "e5-a", {"n4": [line(4, 1000000, "COUNT", "sec=1", "0x400=3", "0x401=2", "all=5")]})

    events = analyze.load_events(tmp_path / "e5-a" / "run0")

    assert analyze.parse_counts(events) == {1: {0x400: 3, 0x401: 2}}
    assert events[0]["all"] == 5


def test_a_glued_line_is_one_bad_line(tmp_path: Path) -> None:
    # the UART runs two lines together: neither can be read as a record, each counts once
    first = line(0, 400, "TX", "id=100", "seq=0")
    second = line(0, 500, "TX", "id=100", "seq=1")
    write_run(tmp_path, "e1-q100", {"n0": [first + "N0 t=500", second + "N0 t=600"]})
    run_dir = tmp_path / "e1-q100" / "run0"

    events, bad = analyze.load_run(run_dir)

    assert events == []
    assert bad == 2
    assert analyze.parse_line(first + "N0 t=500") is None
    # a tag glued behind a name value is a bad line as well
    assert analyze.parse_line(line(0, 500, "BEFORE", "state=error_activeN0", "t=600")) is None
    # the same behind a count stays readable and is still one bad line
    assert analyze.parse_line(line(4, 600, "COUNT", "sec=1", "0x400=3N4", "t=700")) is None


def test_parse_line_ignores_partial_lines() -> None:
    assert analyze.parse_line("") is None
    assert analyze.parse_line("BOOT exp=1") is None
    assert analyze.parse_line("N0 t=12") is None


def test_e1_arrival_is_receive_time_minus_stamped_send_time(tmp_path: Path) -> None:
    write_run(
        tmp_path,
        "e1-q100",
        {
            "n0": [line(0, 0, "BOOT", "exp=1"),
                   line(0, 500, "TX", "id=100", "seq=0"), line(0, 900, "TX", "id=100", "seq=1")],
            "n1": [
                line(1, 0, "BOOT", "exp=1"),
                line(1, 720, "RX", "id=100", "dlc=8", "data=" + e1_frame(500, 0)),
                line(1, 1140, "RX", "id=100", "dlc=8", "data=" + e1_frame(900, 1)),
            ],
        },
    )

    summary = analyze.summarise_e1(tmp_path, "e1-q100")

    assert summary["sent"] == 2
    assert summary["DBGwhat"]
    assert summary["received"] == 2
    assert summary["arrival_us"] == {"n": 2, "median": 240, "p95": 240, "max": 240}
    assert summary["lost"] == 0


def test_uart_carriage_return_does_not_leak_into_the_sequence(tmp_path: Path) -> None:
    # the UART backend writes CRLF: a last `seq=0\r` is no longer glued to the next line, so
    # 0 and 0\r pairs and two frames are neither lost nor reported twice
    write_run(
        tmp_path,
        "e1-q100",
        {
            "n0": [line(0, 0, "BOOT", "exp=1"), line(0, 500, "TX", "id=100", "seq=0") + "\r",
                   line(0, 900, "TX", "id=100", "seq=1") + "\r"],
            "n1": [line(1, 0, "BOOT", "exp=1"),
                   line(1, 720, "RX", "id=100", "dlc=8", "data=" + e1_frame(500, 0)),
                   line(1, 1140, "RX", "id=100", "dlc=8", "data=" + e1_frame(900, 1))],
        },
    )

    summary = analyze.summarise_e1(tmp_path, "e1-q100")

    assert summary["lost"] == 0
    assert summary["duplicates"] == 0


def test_e1_counts_a_lost_frame(tmp_path: Path) -> None:
    write_run(
        tmp_path,
        "e1-q100",
        {"n0": [line(0, 500, "TX", "id=100", "seq=0"), line(0, 900, "TX", "id=100", "seq=1")],
         "n1": [line(1, 720, "RX", "id=100", "dlc=8", "data=" + e1_frame(500, 0))]},
    )

    assert analyze.summarise_e1(tmp_path, "e1-q100")["lost"] == 1


def test_e1_counts_a_repeated_receive_as_a_duplicate(tmp_path: Path) -> None:
    # RX lines carry the seq only in the payload; taken from `seq=` every frame read -1
    write_run(
        tmp_path,
        "e1-q100",
        {"n0": [line(0, 500, "TX", "id=100", "seq=0"), line(0, 900, "TX", "id=100", "seq=1")],
         "n1": [line(1, 720, "RX", "id=100", "dlc=8", "data=" + e1_frame(500, 0)),
                line(1, 1140, "RX", "id=100", "dlc=8", "data=" + e1_frame(900, 1)),
                line(1, 1150, "RX", "id=100", "dlc=8", "data=" + e1_frame(900, 1))]},
    )

    summary = analyze.summarise_e1(tmp_path, "e1-q100")

    assert summary["duplicates"] == 1
    assert summary["received"] == 2


def test_e1_sender_loopback_receive_is_no_duplicate(tmp_path: Path) -> None:
    # n0 logs its own frame twice (hub loopback) and n1 once: one line per node and frame,
    # never a duplicate
    write_run(
        tmp_path,
        "e1-q100",
        {"n0": [line(0, 500, "TX", "id=100", "seq=0"),
                line(0, 600, "RX", "id=100", "dlc=8", "data=" + e1_frame(500, 0))],
         "n1": [line(1, 720, "RX", "id=100", "dlc=8", "data=" + e1_frame(500, 0))]},
    )

    summary = analyze.summarise_e1(tmp_path, "e1-q100")

    assert summary["duplicates"] == 0
    assert summary["received"] == 1


def test_e1_later_booting_receiver_does_not_add_its_boot_gap(tmp_path: Path) -> None:
    # n1 powers up 100 us after n0; n0's frame leaves at 20000 and still arrives 20 us later
    write_run(
        tmp_path,
        "e1-q100",
        {"n0": [line(0, 0, "BOOT", "exp=1"), line(0, 20000, "TX", "id=100", "seq=0")],
         "n1": [line(1, 100, "BOOT", "exp=1"),
                line(1, 20020, "RX", "id=100", "dlc=8", "data=" + e1_frame(20000, 0))]},
    )

    summary = analyze.summarise_e1(tmp_path, "e1-q100")

    assert summary["arrival_us"] == {"n": 1, "median": 20, "p95": 20, "max": 20}


def test_e1_counts_a_txdone_cut_after_ret_zero(tmp_path: Path) -> None:
    # a frame is delivered into n0's own RX callback while "TXDONE ... ret=0" prints; the
    # rest of the line is lost and the TXDONE counts as bad, the ret=0 still counts
    write_run(
        tmp_path,
        "e1-q100",
        {"n0": [line(0, 500, "TX", "id=100", "seq=0"), line(0, 500, "TXDONE", "seq=0", "ret=0"),
                line(0, 600, "RX", "id=100", "dlc=8", "data=" + e1_frame(500, 0)),
                "N0 t="],
         "n1": [line(1, 620, "RX", "id=100", "dlc=8", "data=" + e1_frame(500, 0))]},
    )

    summary = analyze.summarise_e1(tmp_path, "e1-q100")

    assert summary["tx_ok"] == 1
    assert summary["bad_lines"] == 1


def test_e1_missing_run_is_null_not_an_error(tmp_path: Path) -> None:
    assert analyze.summarise_e1(tmp_path, "e1-q10") == {"run": None}


def test_e2_order_counts_who_arrived_first(tmp_path: Path) -> None:
    round0 = e1_frame(1000, 0)
    round1 = e1_frame(11000, 1)
    write_run(
        tmp_path,
        "e2",
        {
            "n0": [line(0, 1000, "TX", "round=0"), line(0, 11000, "TX", "round=1")],
            "n1": [line(1, 1000, "TX", "round=0"), line(1, 11000, "TX", "round=1")],
            "n2": [
                line(2, 1240, "RX", "id=200", "dlc=8", "data=" + round0),
                line(2, 1320, "RX", "id=100", "dlc=8", "data=" + round0),
                line(2, 11180, "RX", "id=100", "dlc=8", "data=" + round1),
                line(2, 11240, "RX", "id=200", "dlc=8", "data=" + round1),
            ],
        },
    )

    summary = analyze.summarise_e2(tmp_path)

    assert summary["tx_identical_slot"] == 2
    assert summary["lower_id_first"] == 1
    assert summary["higher_id_first"] == 1
    assert summary["both"] == 2
    assert summary["one_of_two"] == 0


def test_e2_counts_a_round_with_one_frame_only(tmp_path: Path) -> None:
    write_run(
        tmp_path,
        "e2",
        {"n0": [line(0, 1000, "TX", "round=0")], "n1": [line(1, 1000, "TX", "round=0")],
         "n2": [line(2, 1200, "RX", "id=100", "dlc=8", "data=" + e1_frame(1000, 0))]},
    )

    summary = analyze.summarise_e2(tmp_path)

    assert summary["both"] == 0
    assert summary["one_of_two"] == 1


def test_e3_hop_is_sink_minus_gateway_receive_and_hub_a_drop_is_seen(tmp_path: Path) -> None:
    sent = e1_payload(22850, 7)  # source payload: the source's send time, then its seq
    gateway_stamp = e1_frame(23000, 7)  # the gateway overwrites the send time with its receive
    write_run(
        tmp_path,
        "e3",
        {
            "n0": [line(0, 0, "BOOT", "exp=3"), line(0, 3000, "TX", "id=300", "seq=6"),
                   line(0, 22850, "TX", "id=300", "seq=7")],
            "n1": [line(1, 0, "BOOT", "exp=3"),
                   line(1, 23000, "RX", "id=300", "dlc=8", "q=0", "data=" + sent),
                   line(1, 23500, "FWD", "id=4ff", "dlc=8", "ret=0")],
            "n2": [line(2, 0, "BOOT", "exp=3"),
                   line(2, 24000, "RX", "id=4ff", "dlc=8", "data=" + gateway_stamp)],
        },
    )

    summary = analyze.summarise_e3(tmp_path)

    assert summary["arrived_on_a"] == 1
    assert summary["forwarded"] == 1
    assert summary["lost"] == 1  # seq 6 left before the gateway's filter existed
    assert summary["lost_without_first"] == 0
    assert summary["hop_us"] == {"n": 1, "median": 1000, "p95": 1000, "max": 1000}
    assert summary["end_to_end_us"]["median"] == 1150


def test_e3_lost_frame_before_the_gateway_filter_exists_is_reported_twice(tmp_path: Path) -> None:
    # the source's first frame leaves before the gateway has a filter: lost is 1, the first
    # frame is discounted
    late = e1_frame(3012000, 11)
    write_run(
        tmp_path,
        "e3",
        {
            "n0": [line(0, 0, "BOOT", "exp=3"), line(0, 3002000, "TX", "id=300", "seq=10"),
                   line(0, 3012000, "TX", "id=300", "seq=11")],
            "n1": [],
            "n2": [line(2, 0, "BOOT", "exp=3"),
                   line(2, 3012200, "RX", "id=4ff", "dlc=8", "data=" + late)],
        },
    )

    summary = analyze.summarise_e3(tmp_path)

    assert summary["lost"] == 1
    assert summary["lost_without_first"] == 0


def test_e3_gateway_lines_counts_the_gateway_receives(tmp_path: Path) -> None:
    # the gateway logs RX (and FWD), never TX; gateway_lines is its RX count of the source id
    frame = e1_frame(2000, 1)
    write_run(
        tmp_path,
        "e3",
        {
            "n0": [line(0, 0, "BOOT", "exp=3"), line(0, 2000, "TX", "id=300", "seq=1")],
            "n1": [line(1, 0, "BOOT", "exp=3"), line(1, 500, "FILTER", "id=300", "slot=0"),
                   line(1, 2150, "RX", "id=300", "dlc=8", "q=0", "data=" + frame),
                   line(1, 2200, "FWD", "id=4ff", "ret=0")],
            "n2": [line(2, 0, "BOOT", "exp=3"),
                   line(2, 2300, "RX", "id=4ff", "dlc=8", "data=" + frame)],
        },
    )

    summary = analyze.summarise_e3(tmp_path)

    assert summary["gateway_lines"] == 1
    assert summary["forwarded"] == 1
    assert summary["received"] == 1
    assert summary["lost"] == 0


def test_e3_frame_sent_after_the_gateway_filter_exists_is_forwarded(tmp_path: Path) -> None:
    # the gateway's filter exists at its t=500 us: seq 0 (300 us) is lost, seq 1 (10.3 ms)
    # is forwarded and counted even though it is under the old 20 ms cutoff
    payload = e1_payload(10300, 1)
    gateway_stamp = e1_frame(10400, 1)
    write_run(
        tmp_path,
        "e3",
        {
            "n0": [line(0, 0, "BOOT", "exp=3"), line(0, 300, "TX", "id=300", "seq=0"),
                   line(0, 10300, "TX", "id=300", "seq=1")],
            "n1": [line(1, 0, "BOOT", "exp=3"), line(1, 500, "FILTER", "id=300", "slot=0"),
                   line(1, 10400, "RX", "id=300", "dlc=8", "q=0", "data=" + payload),
                   line(1, 10400, "FWD", "id=4ff", "ret=0")],
            "n2": [line(2, 0, "BOOT", "exp=3"),
                   line(2, 10500, "RX", "id=4ff", "dlc=8", "data=" + gateway_stamp)],
        },
    )

    summary = analyze.summarise_e3(tmp_path)

    assert summary["sent"] == 2
    assert summary["gateway_lines"] == 1
    assert summary["forwarded"] == 1
    assert summary["received"] == 1
    assert summary["lost"] == 1
    assert summary["lost_without_first"] == 0


def test_e3_gateway_echo_on_its_own_bus_is_flagged(tmp_path: Path) -> None:
    frame = e1_frame(2600, 7)
    write_run(
        tmp_path,
        "e3",
        {
            "n0": [line(0, 2000, "TX", "seq=7")],
            "n1": [line(1, 2150, "RX", "id=300", "dlc=8", "data=" + frame)],
            "n2": [line(2, 2600, "RX", "id=4ff", "dlc=8", "data=" + frame)],
        },
    )
    assert analyze.summarise_e3(tmp_path)["id_level"] is True


def test_e3_gateway_listening_to_its_own_output_fails_id_level(tmp_path: Path) -> None:
    frame = e1_frame(2150, 7)
    write_run(
        tmp_path,
        "e3",
        {
            "n0": [line(0, 2000, "TX", "seq=7")],
            "n1": [line(1, 2150, "RX", "id=300", "dlc=8", "data=" + frame),
                   line(1, 2600, "ECHO", "id=4ff", "dlc=8", "data=" + frame)],
            "n2": [line(2, 2600, "RX", "id=4ff", "dlc=8", "data=" + frame)],
        },
    )
    assert analyze.summarise_e3(tmp_path)["id_level"] is False


def test_e3_frame_lost_on_hub_a_is_not_forwarded(tmp_path: Path) -> None:
    write_run(tmp_path, "e3", {"n0": [line(0, 2000, "TX", "seq=7")], "n1": [], "n2": []})

    summary = analyze.summarise_e3(tmp_path)

    assert summary["sent"] == 1
    assert summary["arrived_on_a"] == 0
    assert summary["forwarded"] == 0


def test_e4_reports_error_passive_state_after_send(tmp_path: Path) -> None:
    write_run(
        tmp_path,
        "e4",
        {"n0": [line(0, 100, "BEFORE", "seq=0", "get=0", "state=error_active", "tec=0", "rec=0"),
                line(0, 100, "SEND", "seq=0", "ret=0"),
                line(0, 100, "AFTER", "seq=0", "get=0", "state=error_passive", "tec=128", "rec=0")]},
    )

    summary = analyze.summarise_e4(tmp_path)

    assert summary["states_after"] == {"error_passive": 1}
    assert summary["max_tec"] == 128
    assert summary["send_ret"] == {"0": 1}


def test_e5_totals_lost_frames_and_peak_memory(tmp_path: Path) -> None:
    write_run(
        tmp_path,
        "e5-a",
        {"n0": [line(0, 4000, "TX", "id=400", "seq=0")],
         "n4": [line(4, 1000000, "COUNT", "sec=1", "0x400=1", "0x401=0", "0x402=0", "0x403=0", "all=1")]},
        wall_s=20,
        extra="Maximum resident set size (kbyte): 2048\n",
    )

    summary = analyze.summarise_e5(tmp_path, "e5-a")

    assert summary["lost"] == 0
    assert summary["peak_mib"] == 2.0
    assert summary["wall_s_per_virtual_s"] == 20.0


def test_counts_do_not_treat_a_glued_node_tag_as_a_hex_id() -> None:
    # `2N4` is glued: the count reads, but the line is flagged and does not count on its own
    assert analyze.parse_line("N4 t=100 COUNT sec=1 0x400=3 0x401=2N4 x") is None
    event = analyze.parse_line("N4 t=100 COUNT sec=1 0x400=3 0x401=2")

    assert event is not None
    assert analyze.parse_counts([event]) == {1: {0x400: 3, 0x401: 2}}


def test_a_glued_id_or_counter_key_makes_the_line_bad() -> None:
    # ids are 11 bits and print as up to three hex digits; glued behind one is the next tag
    assert analyze.parse_line(line(0, 4000, "TX", "id=4ff", "seq=0"))["id"] == 0x4FF
    assert analyze.parse_line(line(0, 4000, "TX", "id=400N0", "t=5000")) is None
    # `400` glued to `N4`: four hex digits would still fit, so the length cannot bound it
    assert analyze.parse_line(line(0, 4000, "TX", "id=400N4 t=5000")) is None


def test_identical_logs_compares_both_runs(tmp_path: Path) -> None:
    logs = {"n4": [line(4, 1000000, "COUNT", "sec=1", "0x400=1")]}
    write_run(tmp_path, "e5-a", logs)
    write_run(tmp_path, "e5-b", logs)
    assert analyze.identical_logs(tmp_path) is True

    (tmp_path / "e5-b/run0/uart-n4.log").write_text("other\n")
    assert analyze.identical_logs(tmp_path) is False


def test_identical_logs_is_null_without_a_second_run(tmp_path: Path) -> None:
    write_run(tmp_path, "e5-a", {"n4": []})
    assert analyze.identical_logs(tmp_path) is None


def test_summary_is_json_serialisable(tmp_path: Path) -> None:
    text = json.dumps(analyze.build_summary(tmp_path))
    assert "e1_quantum_10us" in text
    assert "e5_logs_identical" in text