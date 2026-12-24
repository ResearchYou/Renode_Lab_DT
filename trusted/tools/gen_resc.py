#!/usr/bin/env python3
"""Write the Renode script of a QuakeNet run (task qn-02): n7 plus any subset of n0..n6.

    gen_resc.py --n7 n7.elf --teststation ts.elf --stations 2,4 --out-dir /tmp/qn02 \
        --seconds 40 --f4 --f5
    gen_resc.py --n7 n7.elf --centre centre.elf --station-elf station.elf --stations 1,2,3,4,5,6 \
        --resd-dir /tmp/run --truth /tmp/run/truth.json --out-dir /tmp/run --seconds 72

Every machine is an stm32f4_disco on the shared ``radio`` hub (USART3); USART2 of each goes
to its own log file ``<out-dir>/<name>.log``, and what a station gives out on USART3 to
``<out-dir>/<name>.radio`` (check_core.py: did station k send the frames that carry k?). Per machine the script sets:
  - the role word at 0x080FC000: bits 16..23 the station id (n7: 7, centre: 0); the top 16
    bits carry the table magic 0x514E when the machine reads the event table (n7 always; a
    test station reads its scripted PICK time from the same table's word 3);
  - the clock drift as an NVIC frequency ``NOMINAL_HZ * (1 + ppm / 1e6)`` (section 4's ppm
    values: S1 -40, S2 +400, S3 +25, S4 -90, S5 +10, S6 -15, centre +30, n7 0);
  - the boot offset (cpu IsHalted true, thawed at the offset: S2 1.2 s late, others 0-0.3 s);
  - for stations with a RESD (``--resd-dir``), a ``QnAccel`` at 0x50001000 on NVIC line 62
    fed from ``quake_gen.py``'s output.

The script also sets emulation SetGlobalSerialExecution true, creates the radio hub and loads
n7's event table (common/qn_n7_table.h) at QN_N7_TABLE_ADDR with sysbus LoadBinary from
``<out-dir>/n7_table.bin``: four u32 little-endian words (origin_ms, f5_origin_ms, flags,
pick_ms).

A station machine n<k> (k = 1..6, S1..S6) runs the scripted test station when k is in
``--test-stations`` (default: every created station), otherwise --station-elf. n0 runs
--centre when given, otherwise the scripted test station (the smoke has no centre).

Options: --origin-ms (event origin in ms; default: from --truth, else 20000); --f5-origin-ms
(F5 window origin in ms; default: --origin-ms); --f4 / --f5 / --f6 (fault bits in n7's table;
off unless given); --f5-skips (beacons F5 skips); --pick-ms (test stations' scripted PICK
network time in ms; 0 = no PICK);
--seconds; --resc-name; --quantum-ms; --no-teststation (all stations use --station-elf).
"""

from __future__ import annotations

import argparse
import json
import shutil
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

TRUSTED = Path(__file__).resolve().parents[1]
for _p in ("/opt/labkit", str(TRUSTED.parent / "labkit")):
    sys.path.insert(0, _p)

try:
    from labkit.resc import Resc, format_duration  # type: ignore
except ImportError:  # a bare image without labkit: same text, local helpers
    def format_duration(seconds: float) -> str:
        whole = int(seconds)
        hours, rest = divmod(whole, 3600)
        minutes, secs = divmod(rest, 60)
        micros = round((seconds - whole) * 1_000_000)
        if micros >= 1_000_000:
            secs, micros = secs + 1, 0
            if secs >= 60:
                minutes, secs = minutes + 1, 0
            if minutes >= 60:
                hours, minutes = hours + 1, 0
        return f"{hours:02d}:{minutes:02d}:{secs:02d}.{micros:06d}"

    class Resc:  # type: ignore[no-redef]
        """The subset of labkit.resc.Resc this generator uses."""

        def __init__(self) -> None:
            self._lines: list[str] = []

        def comment(self, text: str) -> "Resc":
            self._lines.append(f"# {text}")
            return self

        def raw(self, line: str) -> "Resc":
            self._lines.append(line)
            return self

        def path_add(self, path: str) -> "Resc":
            self._lines.append(f"path add @{path}")
            return self

        def include(self, path: str) -> "Resc":
            self._lines.append(f"include @{path}")
            return self

        def mach_create(self, name: str) -> "Resc":
            self._lines.append(f'mach create "{name}"')
            return self

        def mach_set(self, name: str) -> "Resc":
            self._lines.append(f'mach set "{name}"')
            return self

        def platform(self, repl: str) -> "Resc":
            self._lines.append(f"machine LoadPlatformDescription @{repl}")
            return self

        def load_elf(self, path: str) -> "Resc":
            self._lines.append(f"sysbus LoadELF @{path}")
            return self

        def uart_file(self, uart: str, path: str) -> "Resc":
            self._lines.append(f"sysbus.{uart} CreateFileBackend @{path} true")
            return self

        def quantum(self, seconds: float) -> "Resc":
            self._lines.append(f'emulation SetGlobalQuantum "{format_duration(seconds)}"')
            return self

        def serial_execution(self) -> "Resc":
            self._lines.append("emulation SetGlobalSerialExecution true")
            return self

        def uart_hub(self, hub: str, connections: list[tuple[str, str]]) -> "Resc":
            self._lines.append(f'emulation CreateUARTHub "{hub}"')
            for machine, uart in connections:
                self._lines.append(f'mach set "{machine}"')
                self._lines.append(f"connector Connect sysbus.{uart} {hub}")
            return self

        def run_for(self, seconds: float) -> "Resc":
            self._lines.append(f'emulation RunFor "{format_duration(seconds)}"')
            return self

        def quit(self) -> "Resc":
            self._lines.append("quit")
            return self

        def text(self) -> str:
            return "\n".join(self._lines) + "\n"

        def write(self, path: Path) -> Path:
            path = Path(path)
            path.write_text(self.text(), encoding="utf-8")
            return path

PLATFORM = "stm32f4_discovery-kit.repl"
ROLE_ADDR = 0x080FC000
N7_TABLE_ADDR = 0x080E0000
NOMINAL_HZ = 168_000_000
ACCEL_BASE = 0x50001000
ACCEL_LINE = "IRQ -> nvic@62"
# The crystal's drift is modelled on the NVIC clock only: these count true virtual time whatever it
# is (probe s1-probe-3: TIM2 exact to 1e-4 at any drift), so a station that takes its rate from one
# needs no clock model. Off the bus they read 0; Zephyr does not use them here.
DRIFT_FREE = (*(f"timer{n}" for n in range(1, 15)), "rtc", "iwdg")
ACCEL_START_MS = 0
HUB = "radio"
ROLE_MAGIC_SHIFT = 16
ROLE_MAGIC = 0x514E
N7_FLAG_VALID = 0x80000000
N7_FLAG_F4 = 0x01
N7_FLAG_F5 = 0x02
N7_FLAG_F6 = 0x04
N7_F5_SKIPS_SHIFT = 8  # bits 8..15: beacons F5 skips, 0 = n7's default of 5
N7_IDLE_BIT = 0x01  # low byte of n7's role word: no beacon, sniffer-log only
ROLE_N7 = 7
ROLE_CENTRE = 0
STATION_COUNT = 6
DEFAULT_SECONDS = 72.0
DEFAULT_ORIGIN_MS = 20000

# Section 4: S1 -40, S2 +400, S3 +25, S4 -90, S5 +10, S6 -15, centre +30, n7 0 ppm.
DRIFT_PPM = {0: 30, 1: -40, 2: 400, 3: 25, 4: -90, 5: 10, 6: -15, 7: 0}
# Section 2/4: S2 boots 1.2 s late; every other station 0..0.3 s; n7 and the centre at 0.
BOOT_OFFSET_MS = {0: 0, 1: 100, 2: 1200, 3: 50, 4: 250, 5: 150, 6: 200, 7: 0}


@dataclass(frozen=True)
class Machine:
    name: str
    role: int
    elf: Path
    drift_ppm: int
    boot_ms: int
    resd: Path | None = None


def clock_hz(ppm: int) -> int:
    """Section 4: drift is set on the NVIC clock as a frequency in Hz."""
    return round(NOMINAL_HZ * (1 + ppm / 1e6))


def accel_skip(boot_ms: int) -> int:
    """RESD samples QnAccel drops so that the stream a station reads is in network time.

    The station writes CTRL at network time boot_ms and stamps sample k (from 0) with
    CTRL + (k + 1) * 10 ms, as the statement says. QnAccel delivers RESD index Skip + k as
    sample k (its first tick queues two samples, index 0 and 1), and RESD index i is the ground
    motion at i * 10 ms. The two agree with Skip = boot_ms / 10 + 1; without the + 1 every
    PICK was 10 ms late, a tenth of the pick-accuracy limit."""
    return boot_ms // 10 + 1


def role_word(role: int, reads_table: bool, station_id: int = 0) -> int:
    """Role word: bits 0..7 role, bits 8..15 station id for the test station, bits 16..31
    table magic (QN_N7_ROLE_MAGIC in common/qn_n7_table.h)."""
    word = (role & 0xFF) | ((station_id & 0xFF) << 8)
    return word | ((ROLE_MAGIC << ROLE_MAGIC_SHIFT) if reads_table else 0)


def n7_table_words(origin_ms: int, f5_origin_ms: int, flags: int, pick_ms: int) -> list[int]:
    return [origin_ms & 0xFFFFFFFF, f5_origin_ms & 0xFFFFFFFF, flags & 0xFFFFFFFF,
            pick_ms & 0xFFFFFFFF]


def n7_table_bytes(origin_ms: int, f5_origin_ms: int, f4: bool, f5: bool, pick_ms: int,
                   f6: bool = False, f5_skips: int = 0) -> bytes:
    if not 0 <= f5_skips <= 255:
        raise ValueError(f"f5_skips {f5_skips} is not in 0..255")
    flags = (N7_FLAG_VALID | (N7_FLAG_F4 if f4 else 0) | (N7_FLAG_F5 if f5 else 0)
             | (N7_FLAG_F6 if f6 else 0) | (f5_skips << N7_F5_SKIPS_SHIFT))
    return struct.pack("<4I", *n7_table_words(origin_ms, f5_origin_ms, flags, pick_ms))


def origin_from_truth(truth: Path | None) -> int | None:
    if truth is None:
        return None
    data = json.loads(truth.read_text(encoding="utf-8"))
    return round(float(data["event"]["origin_s"]) * 1000.0)


def build_machines(*, n7: Path, stations: list[int], test_stations: set[int],
                   teststation: Path | None, station_elf: Path | None, centre: Path | None,
                   resd_dir: Path | None, n7_idle: bool = False) -> list[Machine]:
    n7_role = role_word(ROLE_N7, True) | (N7_IDLE_BIT if n7_idle else 0)
    machines: list[Machine] = [Machine("n7", n7_role, n7, DRIFT_PPM[7],
                                       BOOT_OFFSET_MS[7])]
    for k in stations:
        if not 0 <= k <= STATION_COUNT:
            raise ValueError(f"machine number {k} is not in 0..{STATION_COUNT}")
        if k == 0:
            if centre is not None:
                machines.append(Machine("n0", ROLE_CENTRE, centre, DRIFT_PPM[0],
                                        BOOT_OFFSET_MS[0]))
            else:
                if teststation is None:
                    raise ValueError("n0 is the scripted station here; --teststation is missing")
                machines.append(Machine("n0", role_word(0, True, 0), teststation, DRIFT_PPM[0],
                                        BOOT_OFFSET_MS[0]))
            continue
        resd = (resd_dir / f"S{k}.resd") if resd_dir is not None else None
        if k in test_stations:
            if teststation is None:
                raise ValueError(f"station {k} is a test station but --teststation is missing")
            machines.append(Machine(f"n{k}", role_word(0, True, k), teststation, DRIFT_PPM[k],
                                    BOOT_OFFSET_MS[k], resd))
        else:
            if station_elf is None:
                raise ValueError(f"station {k} needs --station-elf")
            machines.append(Machine(f"n{k}", role_word(k, False), station_elf, DRIFT_PPM[k],
                                    BOOT_OFFSET_MS[k], resd))
    return machines


def build_script(machines: list[Machine], *, out_dir: Path, n7_table: Path, seconds: float,
                 quantum_ms: float | None = None) -> Resc:
    # order the machines so the stderr/stray first machine is n7 and S2 boots at the end
    script = Resc()
    script.comment(f"QuakeNet run: {', '.join(m.name for m in machines)}, {seconds:g} virtual s")
    renode_dir = Path(shutil.which("renode") or "renode").resolve().parent
    script.path_add(str(renode_dir))
    script.path_add(str(renode_dir / "platforms/boards"))
    if any(m.resd is not None for m in machines):
        # the C# include goes before any machine exists, or it is ignored
        script.include(str(TRUSTED / "renode" / "QnAccel.cs"))
    script.raw("emulation SetGlobalSerialExecution true")
    for m in machines:
        script.mach_create(m.name)
        script.mach_set(m.name)
        script.platform(PLATFORM)
        if m.boot_ms > 0:
            script.raw("cpu IsHalted true")
        script.raw(f"sysbus.nvic Frequency {clock_hz(m.drift_ppm)}")
        for peripheral in DRIFT_FREE:
            script.raw(f"sysbus Unregister sysbus.{peripheral}")
        if m.resd is not None:
            script.raw(f'machine LoadPlatformDescriptionFromString "acc: Miscellaneous.QnAccel '
                       f'@ sysbus {ACCEL_BASE:#x} {{ {ACCEL_LINE} }}"')
        script.load_elf(str(m.elf))
        script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {m.role}")
        if (m.role >> ROLE_MAGIC_SHIFT) & 0xFFFF == ROLE_MAGIC:
            # n7 and the scripted stations both read the event table from their own flash
            script.raw(f"sysbus LoadBinary @{n7_table.resolve()} 0x{N7_TABLE_ADDR:08X}")
        script.uart_file("usart2", str(out_dir / f"{m.name}.log"))
        if m.name != "n7":
            # what this machine's own transmitter gives out: n7 hears only what a frame claims
            script.uart_file("usart3", str(out_dir / f"{m.name}.radio"))
        if m.resd is not None:
            script.raw(f"sysbus.acc Path @{m.resd.resolve()}")
            script.raw(f'sysbus.acc StartMs "{ACCEL_START_MS}"')
            script.raw(f'sysbus.acc Skip "{accel_skip(m.boot_ms)}"')
    script.uart_hub(HUB, [(m.name, "usart3") for m in machines])
    if quantum_ms:
        script.quantum(quantum_ms / 1000.0)
    # Staggered starts: run to each boot offset in order, thaw the machines due there. Machines
    # with no offset started with the CPU running and are not touched.
    offset = 0
    for ms in sorted({m.boot_ms for m in machines if m.boot_ms > 0}):
        script.run_for((ms - offset) / 1000.0)
        offset = ms
        for m in machines:
            if m.boot_ms == ms:
                script.mach_set(m.name)
                script.raw("cpu IsHalted false")
    script.run_for(seconds - offset / 1000.0)
    script.quit()
    return script


def parse_list(text: str) -> list[int]:
    return sorted({int(p) for p in text.split(",") if p.strip()})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--n7", type=Path, required=True)
    parser.add_argument("--teststation", type=Path)
    parser.add_argument("--station-elf", type=Path)
    parser.add_argument("--centre", type=Path)
    parser.add_argument("--stations", type=str, default="")
    parser.add_argument("--test-stations", type=str, default="")
    parser.add_argument("--no-teststation", action="store_true")
    parser.add_argument("--resd-dir", type=Path)
    parser.add_argument("--origin-ms", type=int)
    parser.add_argument("--f5-origin-ms", type=int)
    parser.add_argument("--f4", action="store_true")
    parser.add_argument("--f5", action="store_true")
    parser.add_argument("--f5-skips", type=int, default=0,
                        help="beacons F5 skips (0 = n7's default of 5)")
    parser.add_argument("--f6", action="store_true",
                        help="never acknowledge S1's PICK (retransmission limit)")
    parser.add_argument("--pick-ms", type=int, default=0)
    parser.add_argument("--truth", type=Path)
    parser.add_argument("--seconds", type=float, default=DEFAULT_SECONDS)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--resc-name", default="quakenet.resc")
    parser.add_argument("--quantum-ms", type=float)
    parser.add_argument("--n7-idle", action="store_true")
    args = parser.parse_args()

    for name, path in (("--n7", args.n7), ("--teststation", args.teststation),
                       ("--station-elf", args.station_elf), ("--centre", args.centre)):
        if path is not None and not path.is_file():
            parser.error(f"{name}: no ELF at {path}")
    stations = parse_list(args.stations)
    if args.no_teststation:
        test_stations: set[int] = set()
    elif args.test_stations.strip():
        test_stations = set(parse_list(args.test_stations))
    else:
        test_stations = {k for k in stations if k != 0}

    origin_ms = args.origin_ms
    if origin_ms is None:
        origin_ms = origin_from_truth(args.truth)
    if origin_ms is None:
        origin_ms = DEFAULT_ORIGIN_MS
    f5_origin_ms = args.f5_origin_ms if args.f5_origin_ms is not None else origin_ms

    args.out_dir.mkdir(parents=True, exist_ok=True)
    out_dir = args.out_dir.resolve()
    n7_table = out_dir / "n7_table.bin"
    n7_table.write_bytes(n7_table_bytes(origin_ms, f5_origin_ms, args.f4, args.f5,
                                        args.pick_ms, args.f6, args.f5_skips))

    try:
        machines = build_machines(
            n7=args.n7.resolve(), stations=stations, test_stations=test_stations,
            teststation=args.teststation.resolve() if args.teststation else None,
            station_elf=args.station_elf.resolve() if args.station_elf else None,
            centre=args.centre.resolve() if args.centre else None,
            resd_dir=args.resd_dir.resolve() if args.resd_dir else None,
            n7_idle=args.n7_idle)
    except ValueError as exc:
        parser.error(str(exc))

    script = build_script(machines, out_dir=out_dir, n7_table=n7_table, seconds=args.seconds,
                          quantum_ms=args.quantum_ms)
    path = script.write(out_dir / args.resc_name)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
