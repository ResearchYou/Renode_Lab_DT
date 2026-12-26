"""The C of the trusted nodes, built with gcc, against the Python model."""
import ctypes as C
import random
import re
import shutil
import subprocess

import pytest
from conftest import ROOT

import plan_page
from trusted.model import cg_plan as p

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="no gcc")
NODE = ROOT / "trusted" / "node"


class Op(C.Structure):
    _fields_ = [("t_ms", C.c_uint32), ("think_ms", C.c_uint16), ("op", C.c_uint8), ("event", C.c_uint8)] + [
        (n, C.c_uint16) for n in ("n", "nbytes", "cut0", "cut1", "pause_ms", "nresp", "timeout_ms", "hold_ms")]


class Reply(C.Structure):
    _fields_ = [("txn", C.c_uint32), ("n", C.c_uint16), ("action", C.c_uint8), ("delay_ms", C.c_uint16),
                ("cut0", C.c_uint16), ("cut1", C.c_uint16), ("len", C.c_uint16), ("frame", C.c_uint8 * 260)]


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    so = tmp_path_factory.mktemp("native") / "cg.so"
    subprocess.run(["gcc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-O1", "-shared", "-fPIC",
                    f"-I{NODE / 'include'}", f"-I{NODE / 'device' / 'src'}", "-o", str(so),
                    str(ROOT / "tests" / "native" / "harness.c"), str(NODE / "device" / "src" / "dev_logic.c")],
                   check=True)
    lib = C.CDLL(str(so))
    lib.t_data_word.restype = C.c_uint16
    lib.t_crc16.restype = C.c_uint16
    lib.t_crc32.restype = C.c_uint32
    lib.t_page.restype = C.c_char_p
    return lib


def test_data_rule_is_the_model(lib):
    rng = random.Random(1)
    for _ in range(2000):
        args = (rng.getrandbits(32), rng.randrange(256), rng.randrange(65536), rng.randrange(1000))
        assert lib.t_data_word(*args) == p.data_word(*args)


def test_data_changes_with_each_transaction():
    assert len({p.data_word(1, 5, 100, txn) for txn in range(100)}) >= 99


def test_crcs_are_the_model(lib):
    rng = random.Random(2)
    assert p.crc16(bytes.fromhex("010300000001")).to_bytes(2, "little").hex() == "840a"
    for n in (1, 2, 8, 255):
        data = rng.randbytes(n)
        assert lib.t_crc16(data, n) == p.crc16(data)
        assert lib.t_crc32(data, n) == __import__("zlib").crc32(data)


def test_c_accepts_the_pages_and_refuses_damaged_ones(lib):
    for name, page in plan_page.pages(p.draw(1, 2)).items():
        role = C.c_uint32()
        assert lib.t_page(page, C.byref(role)) == b"" and role.value == plan_page.ROLES[name]
        for at, why in ((0, b"magic"), (4, b"version"), (len(page) - 1, b"crc")):
            bad = bytearray(page)
            bad[at] ^= 1
            assert lib.t_page(bytes(bad), C.byref(role)) == why


def test_c_reads_the_operations_of_a_client_page(lib):
    plan = p.draw(3, 2)
    for client in p.CLIENTS:
        page = plan_page.client_page(plan, client)
        for k, want in enumerate(plan_page.parse(page)["ops"]):
            op, data = Op(), C.create_string_buffer(2000)
            n = lib.t_op(page, k, C.byref(op), data)
            assert data.raw[:n].hex() == want["data"]
            assert (op.t_ms, op.think_ms, op.n, (op.cut0, op.cut1), op.hold_ms) == (
                want["t_ms"], want["think_ms"], want["n"], want["cuts"], want["hold_ms"])
        assert lib.t_op(page, len(plan.ops[client]), C.byref(Op()), None) == -1


def test_names_in_c_are_the_names_of_the_model():
    header = (NODE / "include" / "cg_page.h").read_text()
    for table, names in (("cg_event_names", p.EVENTS), ("cg_action_names", p.ACT_NAMES)):
        body = re.search(table + r"\[[A-Z_]*\] = \{(.*?)\};", header, re.S)[1]
        assert tuple(re.findall(r'"(\w+)"', body)) == names


def init_device(lib, plan, device):
    """The C device keeps a pointer into its page, as the firmware does into flash: keep the buffer."""
    init_device.page = C.create_string_buffer(plan_page.device_page(plan, device))
    assert lib.t_dev_init(init_device.page)


def data_of(reply):
    return bytes(reply.frame[:reply.len])


@pytest.mark.parametrize("level,seed", ((2, 1), (2, 2), (1, 9)))
def test_the_device_answers_every_request_of_the_plan_as_planned(lib, level, seed):
    plan = p.draw(seed, level)
    rules = {r.n: r for r in plan.rules}
    for device, unit in (("fridge", plan.unit_a), ("rack", plan.unit_b)):
        init_device(lib, plan, device)
        txn, coil_writes = 0, 0
        for _, _, a in plan.requests():
            if a.n not in rules or rules[a.n].unit not in (0, unit):
                continue
            rule, pdu = rules[a.n], bytes.fromhex(a.pdu)
            frame = p.rtu_frame(a.unit, pdu)
            assert lib.t_dev_find(frame, len(frame)) == 0
            r = Reply()
            lib.t_dev_request(frame, len(frame), C.byref(r))
            txn += 1
            assert (r.txn, r.n, r.action, r.delay_ms) == (txn, a.n, rule.action, rule.delay_ms)
            if pdu[0] in (5, 15):
                coil_writes += 1 if pdu[0] == 5 else int.from_bytes(pdu[3:5], "big")
            if a.unit == 0 or rule.action == p.ACT_SILENT:
                assert r.len == 0
                continue
            out, size = data_of(r), p.reply_len(pdu, plan, a.unit)
            assert (r.cut0, r.cut1) == rule.cuts
            good = p.crc16(out[:-2]).to_bytes(2, "little") == out[-2:]
            if rule.action == p.ACT_BAD_CRC:
                assert not good and r.len == size
            elif rule.action == p.ACT_TRUNCATED:
                assert 2 < r.len <= size - rule.param or r.len == 2
                assert not good
            elif rule.action == p.ACT_WRONG_ADDR:
                assert good and out[0] == rule.param != unit and r.len == size
            elif rule.action == p.ACT_WRONG_FUNC:
                assert good and out[0] == unit and out[1] == rule.param != pdu[0] and r.len == size
            else:
                assert good and r.len == size and out[0] == unit
                code = p.exception_code(plan, unit, pdu)
                if a.expect == "reply":
                    assert code == 0, "a request that expects data must not run into an exception"
                if a.expect in ("exc01", "exc02"):
                    assert code == int(a.expect[-1])
                if code:
                    assert out[1:3] == bytes([pdu[0] | 0x80, code])
                elif pdu[0] in (3, 4):
                    addr, qty = int.from_bytes(pdu[1:3], "big"), int.from_bytes(pdu[3:5], "big")
                    words = b"".join(p.data_word(seed, unit, addr + i, txn).to_bytes(2, "big") for i in range(qty))
                    assert out[1:-2] == bytes([pdu[0], 2 * qty]) + words
                elif pdu[0] == 2:
                    addr, qty = int.from_bytes(pdu[1:3], "big"), int.from_bytes(pdu[3:5], "big")
                    bits = sum((p.data_word(seed, unit, addr + i, txn) & 1) << i for i in range(qty))
                    assert out[3:-2] == bits.to_bytes((qty + 7) // 8, "little")
                elif pdu[0] in (5, 6, 15, 16):
                    assert out[1:-2] == pdu[:5]
        assert lib.t_coil_events() == coil_writes


def test_a_truncated_frame_that_still_checks_out_is_cut_again(lib):
    frame = bytearray.fromhex("d402070ce2790c45f7007f")
    assert p.crc16(bytes(frame[:-2])).to_bytes(2, "little") == bytes(frame[-2:])
    buf = (C.c_uint8 * len(frame)).from_buffer_copy(frame)
    lib.t_trim_crc.argtypes = [C.POINTER(C.c_uint8), C.c_uint16]
    lib.t_trim_crc.restype = C.c_uint16
    n = lib.t_trim_crc(buf, len(frame))
    out = bytes(buf[:n])
    assert out.hex() == "d402070ce2790c45f700"
    assert p.crc16(out[:-2]).to_bytes(2, "little") != out[-2:]


def read_coil(lib, unit, addr):
    frame = p.rtu_frame(unit, b"\x01" + addr.to_bytes(2, "big") + b"\x00\x01")
    r = Reply()
    lib.t_dev_request(frame, len(frame), C.byref(r))
    return r.frame[3]


def test_coils_keep_what_was_written_and_broadcasts_move_both(lib):
    plan = p.draw(1, 2)
    addr = plan.coil_base + 7
    for device, unit in (("fridge", plan.unit_a), ("rack", plan.unit_b)):
        init_device(lib, plan, device)
        for target, value in ((unit, 0xFF00), (0, 0), (0, 0xFF00)):
            frame = p.rtu_frame(target, b"\x05" + addr.to_bytes(2, "big") + value.to_bytes(2, "big"))
            r = Reply()
            lib.t_dev_request(frame, len(frame), C.byref(r))
            assert r.len == (0 if target == 0 else 8)
            assert read_coil(lib, unit, addr) == (1 if value else 0)


def test_a_request_glued_to_other_bytes_is_still_found(lib):
    plan = p.draw(1, 1)
    init_device(lib, plan, "fridge")
    mine = p.rtu_frame(plan.unit_a, b"\x03" + plan.hold_base[plan.unit_a].to_bytes(2, "big") + b"\x00\x02")
    other = p.rtu_frame(plan.unit_b, bytes.fromhex("030400010002"))
    assert lib.t_dev_find(other + mine, len(other + mine)) == len(other)
    assert lib.t_dev_find(other, len(other)) == -1
    bad = bytearray(mine)
    bad[-1] ^= 1
    assert lib.t_dev_find(bytes(bad), len(bad)) == -1
