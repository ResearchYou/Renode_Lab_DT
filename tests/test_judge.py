from __future__ import annotations

import struct

import judge
import pytest
import token_script as ts
from test_mock_host import right_answer
from twin import dump_text

SER1 = judge.CR_SER | 1 << 3
ERASE = f"16 {SER1 | 0x200}\n16 {SER1 | 0x200 | judge.CR_STRT}\n"
PROGRAM = f"16 {judge.CR_PG | 0x200}\n16 {0x200}\n"
REQUESTS = ts.build(3)
CUTS = ts.cut_rows(REQUESTS)


def host_log(requests=REQUESTS, stop=None, answers=None) -> str:
    lines = [f"SCRIPT rows={len(requests)}"]
    counter = 0
    for n, r in enumerate(requests, 1):
        lines.append(f"OUT row={n} label={r.label} touch=1 frame={r.frame().hex().upper()}")
        if n == stop:
            lines.append(f"LATE row={n} label={r.label}")
            break
        counter += r.is_auth and r.expected == "OK"
        frame = (answers or {}).get(r.label) or right_answer(r, counter)
        lines.append(f"IN row={n} label={r.label} frame={frame.hex().upper()}")
        if r.cut_after:
            lines += [f"HOLD after={n}", f"RESUME row={n + 1} label=x"]
    return "".join(f"12:00:00.1234 [INFO] mockUsb: MOCK_USB_HOST: {line}\n" for line in lines)


def record(count: int) -> bytes:
    """The record the token writes after request `count`."""
    counter = sum(r.is_auth and r.expected == "OK" for r in REQUESTS[:count])
    pairs = b"".join(struct.pack("<I", r.nonce) + r.challenge for r in ts.ring_after(REQUESTS, count))
    return (judge.RECORD_MAGIC + struct.pack("<I", counter) + bytes(8) + pairs).ljust(308, b"\0")


def sector(count: int) -> bytes:
    """Sector 1 after request `count`: compacted at boot, one record per AUTH since then."""
    boot = max([0] + [n for n in CUTS if n < count])
    data = record(boot) if boot else b""
    data += b"".join(record(n) for n in range(boot + 1, count + 1)
                     if REQUESTS[n - 1].is_auth and REQUESTS[n - 1].expected == "OK")
    return data + b"\xff" * (judge.SECTOR_SIZE - len(data))


def flash(erases=(1, 1, 1), extra_words=0) -> tuple[str, str]:
    console, log = "", ""
    for i, count in enumerate((CUTS[0], CUTS[1], len(REQUESTS))):
        data = sector(count)
        words = sum(data[at:at + 4] != b"\xff" * 4 for at in range(0, len(data), 4))
        console += dump_text(i + 1, data)
        log += ERASE * erases[i] + PROGRAM * (words + extra_words) + f"mark {i + 1}\n"
    return console, log


def failed(log=None, console=None, control=None) -> dict[str, str]:
    c, w = flash()
    verdicts = judge.judge(REQUESTS, log or host_log(), console or c, control or w)
    assert [v.name for v in verdicts] == list(judge.CHECK_NAMES)
    return {v.name: v.detail for v in verdicts if not v.passed}


def test_a_right_session_passes():
    assert failed() == {}


def test_monitor_output_with_colours_and_log_lines_inside_is_read():
    console, _ = flash()
    noisy = console.replace("0x01, ", "0x01, \x1b[0m", 5).replace(
        "[\n", "[\r\n12:00:00.1234 [INFO] cpu: 0x12 0x34\r\n")
    assert failed(console='echo "YK-FLASH-BEGIN 1"\n' + noisy) == {}


TORN = "20:32:53.0583 [INFO] token: Machine paused.\n"


@pytest.mark.parametrize("marker", ["YK-FLASH-BEGIN 2\n", "YK-FLASH-END 2\n"])
def test_a_log_line_that_lands_inside_a_marker_does_not_hide_the_dump(marker):
    """Renode's logger writes its line while the monitor is still echoing a marker, at any character
    (flight yk18: `YK-FLASH-BEGI18:54:07.9040 [INFO] token: Machine paused.` and `N 2` on the next
    line; 4 of 202 rows void, 1 of 12 when the same rows flew again). The log line goes with its own
    newline, so the two halves of the marker meet again."""
    console, _ = flash()
    assert console.count(marker) == 1
    for at in range(len(marker)):
        torn = console.replace(marker, marker[:at] + TORN + marker[at:])
        assert failed(console=torn) == {}, at


def test_a_log_line_that_lands_inside_the_bytes_of_a_dump_does_not_change_them():
    console, _ = flash()
    start = console.index("YK-FLASH-BEGIN 2\n") + len("YK-FLASH-BEGIN 2\n")
    for at in range(start, start + 40):  # inside the first bytes: between and inside `0x..` words
        assert failed(console=console[:at] + TORN + console[at:]) == {}, at


@pytest.mark.parametrize("broken, text", [
    (lambda: dict(log=host_log().replace("SCRIPT rows", "SCRIPT row")), "did not load the script"),
    (lambda: dict(log=host_log().replace(f"RESUME row={CUTS[0] + 1}", "RESUM")), "power cut did not happen"),
    (lambda: dict(log=host_log().replace(REQUESTS[4].frame().hex().upper(), "00" * 64)), "different request"),
    (lambda: dict(console=flash()[0].replace("YK-FLASH-END 2", "")), "dump 2 is missing"),
    (lambda: dict(console=flash()[0].replace("0xFF", "", 1)), "16383 bytes"),
    (lambda: dict(control=flash()[1].replace("mark 3\n", "")), "marks"),
    (lambda: dict(control="garbage\n"), "unreadable"),
])
def test_missing_or_broken_evidence_is_void(broken, text):
    with pytest.raises(judge.Void, match=text):
        failed(**broken())


def test_a_slow_token_fails_and_is_told_why():
    stop = next(n for n, r in enumerate(REQUESTS, 1) if r.label == "AUTH_101")
    out = failed(log=host_log(stop=stop))
    assert "GET_INFO" not in out and "REPLAY_NEXT_SEQ" not in out
    assert f"had not answered request {stop} before the power went off" in out["AUTH_101"]


def answer(label: str, **change) -> dict[str, bytes]:
    request = next(r for r in REQUESTS if r.label == label)
    counter = sum(r.is_auth and r.expected == "OK" for r in REQUESTS[:REQUESTS.index(request) + 1])
    frame = bytearray(right_answer(request, counter))
    for at, value in change.pop("at", {}).items():
        frame[at] ^= value
    frame[62] = ts.crc8(frame[:62]) ^ change.get("crc", 0)
    return {label: bytes(frame)}


@pytest.mark.parametrize("label, change, text", [
    ("AUTH_104", dict(at={41: 0x01}), "mac=BAD"),
    ("REPLAY_STALE", dict(at={41: 0x01}), "mac=NONZERO"),
    ("GET_INFO", dict(at={19: 0x01}), "mac=BAD"),
    ("GET_INFO", dict(at={17: 0x01}), "mac=BAD"),
    ("AUTH_104", dict(at={3: 0x01}), "sequence number"),
    ("AUTH_104", dict(at={63: 0x01}), "guard or CRC-8"),
    ("AUTH_104", dict(crc=1), "guard or CRC-8"),
    ("UNKNOWN_CMD", dict(at={4: 0x01}), "got ERR_TOUCH"),
])
def test_one_wrong_field_fails_that_request_only(label, change, text):
    out = failed(log=host_log(answers=answer(label, **change)))
    assert list(out) == [label] and text in out[label]


def test_printed_lines_are_not_evidence():
    assert "MOCK_USB_HOST" not in "".join(judge.CHECK_NAMES)
    with pytest.raises(judge.Void):
        judge.judge(REQUESTS, "[PASS] GET_INFO\n", "", "")


def test_wear_limit_is_two_erases_per_power_up():
    console, log = flash(erases=(2, 2, 2))
    assert failed(console=console, control=log) == {}
    console, log = flash(erases=(1, 3, 1))
    assert list(failed(console=console, control=log)) == ["FLASH_WEAR"]


def test_one_word_programmed_twice_fails():
    console, log = flash(extra_words=1)
    assert "programmed twice" in failed(console=console, control=log)["FLASH_PROGRAM"]


def test_an_overwritten_record_fails_even_if_the_driver_did_not_see_it():
    """The word counts agree here: a store past the driver leaves no FLASH_CR write."""
    console, log = flash()
    only_newest = record(CUTS[0]) + b"\xff" * (judge.SECTOR_SIZE - 308)
    console = dump_text(1, only_newest) + console[console.index("YK-FLASH-BEGIN 2"):]
    log = ERASE + PROGRAM * 77 + log[log.index("mark 1"):]
    out = failed(console=console, control=log)
    assert list(out) == ["FLASH_PROGRAM"] and "AUTH_FIRST (counter 1)" in out["FLASH_PROGRAM"]


def test_a_sector_that_was_never_erased_fails():
    console, log = flash(erases=(0, 1, 1))
    assert "never erased" in failed(console=console, control=log)["FLASH_PROGRAM"]


def test_byte_access_to_the_control_register_fails():
    console, log = flash()
    assert "byte or halfword" in failed(console=console, control="18 1\n" + log)["FLASH_PROGRAM"]


def test_a_missing_pair_fails_the_flash_checks_only():
    console, log = flash()
    pair = next(r for r in REQUESTS if r.label == "AUTH_109")
    first = console.index("YK-FLASH-BEGIN 2")
    blank = dump_text(2, sector(CUTS[1]).replace(pair.challenge, bytes(32)))
    console = console[:first] + blank + console[console.index("YK-FLASH-BEGIN 3"):]
    out = failed(console=console, control=log)
    assert list(out) == list(judge.FLASH_CHECKS) and "AUTH_109" in out["STATE_IN_FLASH"]
