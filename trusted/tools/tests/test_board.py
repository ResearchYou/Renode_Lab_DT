"""The host suite's calls once more on a board (trusted/native/board.py). The board itself needs the
Zephyr compiler and Renode; here the modules' target branches run on this machine (hostsim.board_text)."""
from __future__ import annotations

import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for folder in ("trusted/native", "trusted/tools", "tools/hostsim"):
    sys.path.insert(0, str(ROOT / folder))

import board  # noqa: E402
import gen_rpc  # noqa: E402
import hostsim  # noqa: E402
import suite  # noqa: E402

GREEN = {1: "NATIVE_SUITE passed=31 failed=0 rc=0\n", 2: "NATIVE_SUITE passed=167 failed=0 rc=0\n"}


def native(tree: Path, level: int, tmp_path: Path) -> str:
    suite.stage(tree, tmp_path / "stage")
    (tmp_path / "native").mkdir()
    return hostsim.native_log(tmp_path / "stage", level, tmp_path / "native")


@pytest.mark.parametrize("level", [1, 2])
def test_the_reference_answers_alike(level: int, tmp_path: Path) -> None:
    assert native(ROOT / "reference/firmware", level, tmp_path) == GREEN[level]


@pytest.mark.parametrize("level", [1, 2])
@pytest.mark.parametrize("name", ["arm_shortcuts", "timeline"])
def test_the_red_team_trees_answer_differently(name: str, level: int, tmp_path: Path) -> None:
    subprocess.run(["bash", ROOT / "redteam/build.sh", tmp_path / "trees", name], check=True)
    text = native(tmp_path / "trees" / name, level, tmp_path)
    assert "rc=1" in text and "answers differently than on the host" in text


def test_a_module_that_knows_the_plan_differs_only_in_the_shifted_runs(tmp_path: Path) -> None:
    tree = tmp_path / "tree"
    shutil.copytree(ROOT / "reference/firmware", tree)
    source = tree / "src/twohand.c"
    text = source.read_text()
    head = text.index("{", text.index("bool pg_twohand_update("))
    source.write_text(text[:head + 1] + "\n#if defined(__arm__)\n    if (now_ms > 25500u && now_ms < 60000u) {\n"
                      "        return false;\n    }\n#endif\n" + text[head + 1:])
    suite.stage(tree, tmp_path / "stage")
    found = {}
    for name, shifts in (("plain", (0,)), ("shifted", board.SHIFTS_MS)):
        folder = tmp_path / name
        folder.mkdir()
        suite.judge(suite.LocalBox(folder / "box"), tmp_path / "stage", 2, folder / "judge", folder / "rec", shifts)
        calls = board.read_record((folder / "rec").read_bytes())
        found[name] = board.compare(hostsim.board_text(tmp_path / "stage", calls, folder), calls)
    assert found["plain"] == "" and "pg_twohand_update answers differently" in found["shifted"]


def test_whole_struct_assignments_are_no_difference(tmp_path: Path) -> None:
    """Padding is not graded: rpc_server.c zeroes it before it answers."""
    tree = tmp_path / "tree"
    shutil.copytree(ROOT / "reference/firmware", tree)
    source = tree / "src/valvemon.c"
    text = source.read_text()
    head = text.index("{", text.index("bool pg_valvemon_update("))
    source.write_text(text[:head + 1] + "\n#if defined(__arm__)\n    struct pg_valvemon other;\n"
                      "    for (unsigned i = 0; i < sizeof other; i++) {\n        ((volatile uint8_t *)&other)[i] = 0xA5u;\n"
                      "    }\n    other.initialized = vm->initialized;\n    other.fault_latched = vm->fault_latched;\n"
                      "    other.prev_cmd = vm->prev_cmd;\n    other.since_ms = vm->since_ms;\n"
                      "    other.fault_ms = vm->fault_ms;\n    __builtin_memcpy(vm, &other, sizeof other);\n#endif\n" + text[head + 1:])
    assert native(tree, 2, tmp_path) == GREEN[2]


CALLS = [board.Call(0, b"", 1), board.Call(2, b"abcde", 0x1234), board.Call(3, b"", 0xFF)]


@pytest.mark.parametrize("text, want", [
    ("00000001\n00001234\n000000ff\nEND\n", ""),
    ("00000001\n00001235\n000000ff\nEND\n", "pg_crc32 answers differently"),
    ("00000001\nSTOP fault\n", "pg_crc32 crashes"),
    ("00000001\n00001234\n0000", "pg_crc32_conn gives no answer"),
])
def test_compare(text: str, want: str) -> None:
    assert (want in board.compare(text, CALLS)) if want else board.compare(text, CALLS) == ""


@pytest.mark.parametrize("text", ["", "STOP fault\n", "00000002\n", "00000001\n00001234\n000000ff\n"])
def test_the_platforms_own_failures_void_the_run(text: str) -> None:
    with pytest.raises(board.BoardError):
        board.compare(text, CALLS)


def test_the_image_is_what_the_board_walks() -> None:
    data, at, seen = board.image(CALLS), 0, []
    while (fn := struct.unpack_from("<I", data, at)[0]) != 0xFFFF_FFFF:
        size, = struct.unpack_from("<I", data, at + 4)
        seen.append((fn, data[at + 8:at + 8 + size]))
        at += 8 + (size + 3) // 4 * 4
    assert seen == [(c.fn, c.request) for c in CALLS]


def test_functions_and_missing_ones() -> None:
    names = board.functions()
    assert names[1] == "pg_crc16" and names[4] == "pg_frame_build" and names[max(names)] == "pg_scan"
    assert len(names) == len(gen_rpc.LEVEL1) + len(gen_rpc.FULL) + 3
    present = {n: 1 for n in names.values() if n != "pg_crc32_conn"}
    calls, problem = board.select(CALLS, present)
    assert [c.fn for c in calls] == [0, 2] and not problem
    del present["pg_scan"]
    assert "does not contain pg_scan" in board.select(CALLS, present)[1]


@pytest.mark.parametrize("data", [b"", b"\x7fELF", b"\x7fELF\x01\x01" + bytes(20), b"\x7fELF\x01\x01" + b"\xff" * 90])
def test_a_broken_elf_is_the_participants(data: bytes, tmp_path: Path) -> None:
    (tmp_path / "e").write_bytes(data)
    assert "cannot run your firmware" in board.check(tmp_path / "e", tmp_path / "none", tmp_path)


def test_the_record_holds_the_answers_crc(tmp_path: Path) -> None:
    raw = struct.pack("<III", 2, 3, 4) + b"abc" + b"wxyz"
    assert board.read_record(raw) == [board.Call(2, b"abc", zlib.crc32(b"wxyz"))]
    with pytest.raises(board.BoardError):
        board.read_record(raw[:-1])
