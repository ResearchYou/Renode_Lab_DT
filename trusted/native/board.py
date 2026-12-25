"""The host suite's calls once more, on an emulated board: does the graded firmware answer alike?

A module can answer the host suite well and still hold other code for the Cortex-M4
(`#if defined(__arm__)`). So the suite records its calls and the answers it accepted (rpc_proxy.c).
One STM32F4 without a kernel gets the channel ELF that is graded, and board.c calls the interface
functions inside it, with the same arguments. Every answer must be the one the host gave. The board
holds calls, not answers: it prints a CRC-32 per answer and the comparison happens here.

The suite's calls run three times, as recorded and 26 s and 35 s later, so that code which waits
for a time of the plan answers differently too. docs/TARGET_SUITE.md has the reasons and limits.
"""
from __future__ import annotations

import re
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_rpc  # noqa: E402

SHIFTS_MS = (0, 26_000, 35_000)
MEMORY, CALLS, SIZE, STACK = 0x9000_0000, 0x9010_0000, 0x400_0000, 0x9010_0000
ROLE_ADDR, ROLE_A = 0x080F_C000, 0x0A
SECONDS = 60.0  # virtual; the reference needs a small part of it, and an idle board costs nothing
CPU_BUDGET_S, WALL_S = 300.0, 600.0
PLATFORM = "stm32f4_discovery-kit.repl"
# Without these in the ELF the board would have nothing to compare.
NEEDED = ("pg_scan_init", "pg_scan_input", "pg_scan_xstate", "pg_scan")


class BoardError(RuntimeError):
    """The platform's part failed: the run is void."""


class Call(NamedTuple):
    fn: int
    request: bytes
    crc: int  # of the answer on the host


def functions() -> dict[int, str]:
    """Number on the wire -> interface function."""
    body = re.search(r"enum pg_rpc_fn \{(.*?)\};", re.sub(r"/\*.*?\*/", "", (HERE / "rpc.h").read_text(), flags=re.S), re.S)
    assert body
    order = [word.split("=")[0].strip() for word in body[1].split(",") if word.strip()]
    names = {row[1]: row[0] for row in (*gen_rpc.LEVEL1, *gen_rpc.FULL)}
    names |= {"FN_FRAME_BUILD": "pg_frame_build", "FN_FRAME_PARSE": "pg_frame_parse", "FN_LAYOUT": "layout"}
    return {number: names[word] for number, word in enumerate(order)}


def read_record(data: bytes) -> list[Call]:
    calls, at = [], 0
    while at < len(data):
        fn, size, answer = struct.unpack_from("<III", data, at)
        at += 12
        if at + size + answer > len(data):
            raise BoardError("the record of the host suite is cut")
        calls.append(Call(fn, data[at:at + size], zlib.crc32(data[at + size:at + size + answer])))
        at += size + answer
    if not calls:
        raise BoardError("the host suite recorded no call")
    return calls


def image(calls: list[Call]) -> bytes:
    """The calls as board.c walks them: number, length, bytes, filled up to a word."""
    parts = [struct.pack("<II", c.fn, len(c.request)) + c.request + bytes(-len(c.request) % 4) for c in calls]
    return b"".join([*parts, struct.pack("<II", 0xFFFF_FFFF, 0)])


def symbols(elf: bytes) -> dict[str, int]:
    """Global functions of a 32-bit little-endian ELF. The file is the participant's: ValueError."""
    try:
        if elf[:6] != b"\x7fELF\x01\x01":
            raise ValueError("not a 32-bit ELF")
        offset, = struct.unpack_from("<I", elf, 32)
        size, count = struct.unpack_from("<HH", elf, 46)
        sections = [struct.unpack_from("<10I", elf, offset + i * size) for i in range(count)]
        out: dict[str, int] = {}
        for section in sections:
            if section[1] != 2:  # SHT_SYMTAB
                continue
            strings = sections[section[6]]
            for at in range(section[4], section[4] + section[5], 16):
                name, value, _size, info, _other, where = struct.unpack_from("<IIIBBH", elf, at)
                if info == 0x12 and where != 0:  # global function, defined here
                    start = strings[4] + name
                    out[elf[start:elf.index(b"\0", start)].decode("ascii", "replace")] = value
        return out
    except (struct.error, IndexError) as err:
        raise ValueError(f"unreadable ELF: {err}") from None


def compare(text: str, calls: list[Call]) -> str:
    """What the board printed against the host's answers: "" or the sentence for the report."""
    names, lines = functions(), text.split("\n")
    whole = lines[:-1]  # the last one has no newline
    for number, call in enumerate(calls):
        line = whole[number] if number < len(whole) else ""
        if re.fullmatch(r"[0-9a-f]{8}", line):
            if int(line, 16) == call.crc:
                continue
            if call.fn == 0:
                raise BoardError("host and board lay out the interface structs differently")
            return (f"on the board {names[call.fn]} answers differently than on the host "
                    f"(call {number} of {len(calls)}): the same module must behave alike in both builds")
        why = "crashes" if line.startswith("STOP") else "gives no answer"
        if number == 0:
            raise BoardError(f"the unit board did not start: {text[:80]!r}")
        return f"on the board {names[call.fn]} {why} where it answers on the host (call {number} of {len(calls)})"
    if whole[len(calls):len(calls) + 1] != ["END"]:
        raise BoardError(f"the unit board did not reach the end: {whole[len(calls):][:1]}")
    return ""


def select(calls: list[Call], present: dict[str, int]) -> tuple[list[Call], str]:
    """The calls whose function is in the firmware. The linker drops the ones main.c never needs."""
    names = functions()
    missing = [name for name in NEEDED if name not in present]
    if missing:
        return [], f"your firmware does not contain {', '.join(missing)}, so the board cannot be compared with the host"
    return [c for c in calls if c.fn == 0 or names[c.fn] in present], ""


def verdict(text: str, problem: str) -> str:
    """The host suite's log with the board's finding in it."""
    return re.sub(r"rc=0$", "rc=1", text, count=1, flags=re.M) + f"NATIVE_ERROR {problem}\n" if problem else text


def compiler() -> str:
    found = shutil.which("arm-zephyr-eabi-gcc") or next(
        (str(p) for root in sorted(Path("/opt").glob("zephyr-sdk*"))
         for p in sorted(root.glob("**/arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc"))), None)
    if not found:
        raise BoardError("no arm-zephyr-eabi-gcc")
    return found


def build(work: Path, present: dict[str, int]) -> Path:
    """board.c and rpc_server.c, with every interface function a call to its address in the ELF."""
    lines = [f"#define {name}(...) ((__typeof__(&{name}))0x{present.get(name, 0) | 1:08x}u)(__VA_ARGS__)"
             for name in functions().values() if name.startswith("pg_")]
    (work / "board_symbols.h").write_text("\n".join(lines) + "\n")
    out = work / "board.elf"
    done = subprocess.run(
        [compiler(), "-mcpu=cortex-m4", "-mthumb", "-std=gnu11", "-O2", "-Wall", "-Werror", "-Wno-unused-function",
         "-ffreestanding", "-DPG_RPC_BOARD", f"-I{work}",
         f"-I{HERE / 'include'}", f"-I{HERE}", "-nostartfiles", "-T", str(HERE / "board.ld"), "-o", str(out),
         str(HERE / "board.c"), str(HERE / "rpc_server.c")], capture_output=True, text=True, cwd=work)
    if done.returncode:
        raise BoardError(f"the unit board did not build: {done.stderr[:600]}")
    return out


def emulate(channel: Path, board: Path, calls: Path, work: Path) -> str:
    """Run the board in Renode, return what it printed."""
    from labkit.resc import Resc, run_renode

    log = work / "board.log"
    root = Path(shutil.which("renode") or "renode").resolve().parent
    script = Resc()
    script.comment("PressGuard: the host suite's calls on one board, no kernel, no other node")
    script.path_add(str(root)).path_add(str(root / "platforms/boards"))
    script.mach_create("unit").mach_set("unit").platform(PLATFORM)
    script.raw(f'machine LoadPlatformDescriptionFromString "calls: Memory.MappedMemory @ sysbus 0x{MEMORY:X} '
               f'{{ size: 0x{SIZE:X} }}"')
    script.raw(f"sysbus LoadELF @{channel} true")  # .data straight to its address in RAM
    script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {ROLE_A}")
    script.raw(f"sysbus LoadELF @{board}")
    script.raw(f"sysbus LoadBinary @{calls} 0x{CALLS:X}")
    script.raw(f"cpu VectorTableOffset 0x{MEMORY:X}")
    script.raw(f"cpu SP 0x{STACK:X}")
    script.raw(f"cpu PC 0x{symbols(board.read_bytes())['pg_board_start'] | 1:X}")
    script.uart_file("usart2", str(log))
    script.raw("logLevel 3")
    # An idle board otherwise sleeps until the host's clock agrees: 66 s instead of the 25 s it works.
    script.raw("emulation SetGlobalAdvanceImmediately true")
    script.run_for(SECONDS)
    script.finish()
    run = run_renode(script.write(work / "board.resc"), work / "board.renode.log", timeout_s=WALL_S,
                     cpu_budget_s=CPU_BUDGET_S, args=("--disable-xwt", "--console", "--plain"), hold_stdin=True)
    print(f"board: Renode {run['wall_seconds']} s wall, {run['cpu_seconds']} s of {CPU_BUDGET_S:g} s processor time")
    if not run["cpu_exceeded"] and (run["exit_code"] != 0 or not run["end_reached"]):
        raise BoardError(f"Renode did not finish the unit board (exit {run['exit_code']}): "
                         + (work / "board.renode.log").read_text(errors="replace")[-400:])
    return log.read_text(errors="replace") if log.is_file() else ""


def check(channel: Path, record: Path, work: Path, run=emulate) -> str:
    """"" when the channel ELF answers the recorded calls as the host did, else the reason."""
    try:
        present = symbols(channel.read_bytes())
    except ValueError as err:
        return f"the board cannot run your firmware: {err}"
    calls, problem = select(read_record(record.read_bytes()), present)
    if problem:
        return problem
    data = image(calls)
    if len(data) > SIZE - (CALLS - MEMORY):
        raise BoardError(f"the recorded calls are too long: {len(data)} bytes")
    work.mkdir(parents=True, exist_ok=True)
    (work / "calls.bin").write_bytes(data)
    text = run(channel.resolve(), build(work, present).resolve(), (work / "calls.bin").resolve(),
               work.resolve())
    problem = compare(text, calls)
    print(f"board: {len(calls)} calls, {problem or 'every answer as on the host'}")
    return problem


if __name__ == "__main__":  # image build: does the unit board compile and link with this SDK?
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        symbols(build(Path(folder), {}).read_bytes())["pg_board_start"]  # noqa: B018 - KeyError when it is missing
    print("board.py: the unit board builds")
