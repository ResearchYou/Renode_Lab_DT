"""Every level 1 module of the computer, compiled with gcc: one test per row of the SPEC table
"Rule | Accepted case | Nearest rejected case" (section 4), then the given files."""

import ctypes
import hashlib
import hmac
import sys
import zlib
from ctypes import c_bool, c_int, c_size_t, c_uint8, c_uint16, c_uint32
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "trusted/native"))

import flight  # noqa: E402
from cs_plan import ORBIT_RATIO  # noqa: E402

SAFE, DETUMBLE, NOMINAL = 0, 1, 2
NOOP, SET_MODE, RESERVED = 0, 1, 2
KEY = bytes(range(16))
LAST = 1000


class TcState(ctypes.Structure):
    _fields_ = [("key", c_uint8 * 16), ("last_counter", c_uint32), ("mode", c_int), ("soc", c_uint8)]


class Tc(ctypes.Structure):
    _fields_ = [("counter", c_uint32), ("opcode", c_uint8), ("arg", c_uint8)]


class Inputs(ctypes.Structure):
    _fields_ = [("soc", c_uint8), ("sun", c_bool), ("switches", c_uint8), ("payload_w10", c_uint8),
                ("array_w10", c_uint8), ("eclipse_entry_ds", c_uint16), ("eclipse_exit_ds", c_uint16),
                ("rate_x100", c_uint16), ("eps_new", c_bool), ("orbit_new", c_bool),
                ("rate_new", c_bool), ("leave_safe", c_bool)]


class Modes(ctypes.Structure):
    _fields_ = [("mode", c_int), ("calm", c_uint8), ("fast", c_uint8), ("spare", c_uint32 * 8)]


class Switches(ctypes.Structure):
    _fields_ = [("adcs", c_bool), ("heater", c_bool), ("payload", c_bool)]


class Planner(ctypes.Structure):
    _fields_ = [("on", c_bool), ("spare", c_uint32 * 8)]


class Header(ctypes.Structure):
    _fields_ = [("version", c_uint8), ("type", c_uint8), ("sec_hdr", c_uint8), ("seq_flags", c_uint8),
                ("apid", c_uint16), ("seq_count", c_uint16), ("length", c_uint16)]


@pytest.fixture(scope="module")
def obc(tmp_path_factory):
    c = ctypes.CDLL(str(flight.build(tmp_path_factory.mktemp("obc"))))
    c.ccsds_build.restype = c_size_t
    c.crc32.restype = c_uint32
    c.modes_switches.restype = Switches
    c.planner_payload.restype = c_bool
    c.record_load.restype = c_bool
    return c


# ---- telecommands -------------------------------------------------------------------------------

def command(counter, opcode=NOOP, arg=0, apid=0x2A, length=13, flip=0):
    head = (0x1000 | apid).to_bytes(2, "big") + (0xC000).to_bytes(2, "big") + length.to_bytes(2, "big")
    body = head + counter.to_bytes(4, "big") + bytes([opcode, arg])
    mac = bytearray(hmac.new(KEY, body, hashlib.sha256).digest()[:8])
    mac[7] ^= flip
    return body + bytes(mac)


class Receiver:
    def __init__(self, obc, mode=SAFE, soc=100):
        self.obc = obc
        self.state = TcState((c_uint8 * 16)(*KEY), LAST, mode, soc)

    def __call__(self, packet):
        tc = Tc()
        code = self.obc.tc_check(ctypes.byref(self.state), packet, c_size_t(len(packet)),
                                 ctypes.byref(tc))
        assert len(packet) < 12 or tc.counter == int.from_bytes(packet[6:10], "big")
        return code


def test_row_length(obc):
    assert Receiver(obc)(command(LAST + 1)) == 0
    assert Receiver(obc)(command(LAST + 1, length=14)) == 1     # one more than the bytes received
    assert Receiver(obc)(command(LAST + 1)[:19]) == 1
    assert Receiver(obc)(command(LAST + 1) + b"\0") == 1


def test_row_apid(obc):
    assert Receiver(obc)(command(LAST + 1, apid=0x2A)) == 0
    assert Receiver(obc)(command(LAST + 1, apid=0x2B)) == 2     # with a valid MAC


def test_row_mac(obc):
    assert Receiver(obc)(command(LAST + 1)) == 0
    assert Receiver(obc)(command(LAST + 1, flip=0x01)) == 3     # bit 0 of the last byte
    assert Receiver(obc)(command(LAST, flip=0x80)) == 3         # bad MAC and bad counter: 3


def test_row_counter_low(obc):
    assert Receiver(obc)(command(LAST + 1)) == 0
    assert Receiver(obc)(command(LAST)) == 4
    rx = Receiver(obc)
    assert [rx(command(LAST + 1)), rx(command(LAST + 1))] == [0, 4]     # replay


def test_row_counter_high(obc):
    assert Receiver(obc)(command(LAST + 64)) == 0
    assert Receiver(obc)(command(LAST + 65)) == 4


def test_row_forged_command_moves_nothing(obc):
    rx = Receiver(obc)
    assert rx(command(LAST + 60, flip=0x01)) == 3
    assert rx(command(LAST + 1)) == 0


def test_row_refused_command_uses_its_counter(obc):
    rx = Receiver(obc, soc=109)
    refused = command(LAST + 1, SET_MODE, DETUMBLE)
    assert rx(refused) == 6
    assert rx(refused) == 4                                     # not 6 again
    assert rx(command(LAST + 2)) == 0
    assert rx.state.last_counter == LAST + 2


def test_row_opcode(obc):
    for opcode, arg in ((NOOP, 0), (SET_MODE, DETUMBLE), (RESERVED, 0)):
        assert Receiver(obc, soc=110)(command(LAST + 1, opcode, arg)) == 0, opcode
    rx = Receiver(obc)
    assert rx(command(LAST + 1, 3)) == 5
    assert rx.state.last_counter == LAST + 1                    # code 5 uses the counter too


def test_row_soc_for_leaving_safe(obc):
    set_mode = command(LAST + 1, SET_MODE, DETUMBLE)
    assert Receiver(obc, soc=110)(set_mode) == 0                # 55.0 %
    assert Receiver(obc, soc=109)(set_mode) == 6                # 54.5 %
    assert Receiver(obc, mode=NOMINAL, soc=150)(set_mode) == 6  # nothing to leave
    assert Receiver(obc, soc=150)(command(LAST + 1, SET_MODE, NOMINAL)) == 6


# ---- modes and switches -------------------------------------------------------------------------

def step(obc, m, **inputs):
    return obc.modes_step(ctypes.byref(m), ctypes.byref(Inputs(**inputs)))


def test_row_soc_trip(obc):
    for mode in (DETUMBLE, NOMINAL):
        m = Modes(mode=mode)
        assert step(obc, m, soc=80, eps_new=True) == mode       # 40.0 % stays
        assert step(obc, m, soc=79, eps_new=True) == SAFE       # 39.5 % trips
    m = Modes(mode=SAFE)
    assert step(obc, m, soc=200, eps_new=True) == SAFE          # no way out without the command
    assert step(obc, m, soc=110, leave_safe=True) == DETUMBLE
    assert step(obc, Modes(mode=DETUMBLE), soc=0) == DETUMBLE   # nothing reported yet


def rates(obc, mode, values):
    m = Modes(mode=mode)
    return [step(obc, m, rate_x100=v, rate_new=True) for v in values]


def test_row_rate(obc):
    assert rates(obc, DETUMBLE, [199] * 10) == [DETUMBLE] * 9 + [NOMINAL]
    assert rates(obc, DETUMBLE, [199] * 9 + [200] + [199] * 9)[-1] == DETUMBLE
    assert rates(obc, DETUMBLE, [199] * 9 + [200] + [199] * 10)[-1] == NOMINAL
    assert rates(obc, NOMINAL, [500] * 20)[-1] == NOMINAL       # 5.00 stays
    assert rates(obc, NOMINAL, [501, 501, 490] * 3)[-1] == NOMINAL
    assert rates(obc, NOMINAL, [501] * 3) == [NOMINAL, NOMINAL, DETUMBLE]
    m = Modes(mode=DETUMBLE)
    for _ in range(30):                                         # steps without a new report
        assert step(obc, m, rate_x100=100) == DETUMBLE


def test_switch_table(obc):
    for mode, sun, ok, expected in (
            (SAFE, False, True, (False, True, False)), (SAFE, True, True, (False, False, False)),
            (DETUMBLE, False, True, (True, True, False)), (DETUMBLE, True, True, (True, False, False)),
            (NOMINAL, False, True, (True, True, False)), (NOMINAL, True, False, (True, False, False)),
            (NOMINAL, True, True, (True, False, True))):
        sw = obc.modes_switches(mode, ctypes.byref(Inputs(sun=sun)), ok)
        assert (sw.adcs, sw.heater, sw.payload) == expected, (mode, sun, ok)


def test_planner_wants_sun_and_enough_charge_at_the_end_of_it(obc):
    def wants(soc, sun=True, entry_ds=0, on=False):
        p = Planner(on=on)
        return obc.planner_payload(ctypes.byref(p), ctypes.byref(
            Inputs(soc=soc, sun=sun, eclipse_entry_ds=entry_ds)))

    assert wants(146) and not wants(145)                        # 73 % to switch on
    assert wants(144, on=True) and not wants(143, on=True)      # 72 % to stay on
    assert not wants(200, sun=False)
    # 19 s of sun left to use: at 110:1 the array charges 0.186 half-percents in each tenth of one
    gain = int(190 * (4.7 - 1.6 * 1.04) * ORBIT_RATIO / 3600 / 10 * 100 * 2 / 10)
    assert gain == 35
    assert wants(146 - gain, entry_ds=200) and not wants(145 - gain, entry_ds=200)


# ---- packets ------------------------------------------------------------------------------------

def test_packet_header_count_and_wrap(obc):
    seq = c_uint16(16383)
    out = (c_uint8 * 20)()
    n = obc.ccsds_build(out, 1, b"\x00\x00\x00\x07\x04", c_size_t(5), ctypes.byref(seq))
    assert bytes(out[:n]) == bytes.fromhex("002affff0005" "01" "0000000704") and seq.value == 0
    n = obc.ccsds_build(out, 2, bytes(10), c_size_t(10), ctypes.byref(seq))
    assert bytes(out[:6]) == bytes.fromhex("002ac000000a") and n == 17 and seq.value == 1


def test_packet_parse_needs_the_length_to_agree(obc):
    h = Header()
    packet = command(LAST + 1)
    assert obc.ccsds_parse(packet, c_size_t(20), ctypes.byref(h)) == 0
    assert (h.version, h.type, h.apid, h.seq_flags, h.length) == (0, 1, 0x2A, 3, 13)
    for n in (6, 19, 21):
        assert obc.ccsds_parse(packet + b"\0", c_size_t(n), ctypes.byref(h)) != 0, n


def test_housekeeping_data(obc):
    out = (c_uint8 * 10)()
    obc.hk_fill(out, ctypes.byref(Inputs(soc=111, sun=True, switches=5, rate_x100=0x1234)),
                NOMINAL, c_uint32(0x01020304))
    assert bytes(out) == bytes.fromhex("02" "6f" "1234" "05" "01" "01020304")


# ---- given files --------------------------------------------------------------------------------

def test_hmac_and_crc_agree_with_python(obc):
    for n in (0, 1, 55, 56, 63, 64, 65, 200):
        key, message = bytes(range(n % 80)), bytes((i * 7) & 0xFF for i in range(n))
        out = (c_uint8 * 32)()
        obc.hmac_sha256(key, c_size_t(len(key)), message, c_size_t(n), out)
        assert bytes(out) == hmac.new(key, message, hashlib.sha256).digest(), n
        assert obc.crc32(message, c_size_t(n)) == zlib.crc32(message), n


def test_level_1_keeps_nothing_over_a_cut(obc):
    record = (c_uint8 * 16)()
    obc.record_store(record)
    assert not obc.record_load(record)
