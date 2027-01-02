#!/usr/bin/env python3
"""Run the swarm natively: the real Renode script, main.c, gateway and validator.

    python3 tests/host_twin.py FIRMWARE_DIR [--sector N] [--tags N] [--seconds N]
                               [--patch FILE] [--keep DIR]

The script generate_swarm_resc.py writes is interpreted line by line. Every machine
is the real main.c compiled for the host with the stand-ins in tests/host_twin/, and
the participant's file is compiled with -D__arm__, so an `#if defined(__arm__)`
branch runs here as it does on the target. The logs have the format of a real run and
go through validate_swarm.py.

What this does not model: radio timing (a packet every 100 ms within 92 m, no loss),
the ARM compiler, stack limits, code that uses Zephyr or raw addresses other than the
journal and one page at the end of the RAM. A verdict from
here is a prediction for the run, not a run.
"""

from __future__ import annotations

import argparse
import inspect
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "docker/scripts"
HOST = ROOT / "tests/host_twin"
REFERENCE = ROOT / "reference/firmware"
SUITE = ROOT / "support/tests"
LABKIT = Path(os.environ.get("LABKIT_DIR") or next(
    (path for path in ("/opt/labkit", Path.home() / "Renode_Lab_DT-factory/factory/kit") if Path(path).is_dir()),
    "/opt/labkit"))
os.environ.setdefault("LABKIT_DIR", str(LABKIT))  # for the scripts the tests start
JOURNAL_BASE = 0xFD000
CONFIG_BASE = 0xFF000
RAM_BASE = 0x20000000
# The one RAM page of host_machine.c that no variable uses, so no start-up code clears it.
RAM_PAGE = 0x3F000
ADVERTISING_MS = 100

sys.path.insert(0, str(SCRIPTS))
from ghosttag_checks import check_id  # noqa: E402
RANGE_M = 92.0


def compile_machine(out: Path, main_c: Path, protocol: Path, include: Path, *defines: str) -> None:
    objects = []
    for source, extra in (
        (main_c, ["-Dmain=machine_main", *defines]),
        (protocol, list(defines)),
        (HOST / "host_machine.c", []),
    ):
        target = out.with_suffix(f".{len(objects)}.o")
        subprocess.run(
            ["gcc", "-std=gnu17", "-O2", "-w", "-I", str(HOST / "stubs"), "-I", str(include)]
            + extra
            + ["-c", str(source), "-o", str(target)],
            check=True,
            capture_output=True,
            text=True,
        )
        objects.append(str(target))
    subprocess.run(["gcc", *objects, "-o", str(out)], check=True, capture_output=True, text=True)


class Machine:
    def __init__(self, name: str) -> None:
        self.name = name
        self.gateway = False
        self.flash = b"\xff" * 8192
        self.ram = bytes(4096)
        self.config = [0] * 5
        self.position = (0.0, 0.0, 0.0)
        self.address = 0
        self.uart: Path | None = None
        self.boot_ms = 0
        self.ran_to = 0
        self.air: list[tuple[int, int, str]] = []  # start, end, payload


class Twin:
    def __init__(self, work: Path, firmware: Path, tags: int, sector: int) -> None:
        self.build = work / "build"
        self.output = work / "output"
        self.build.mkdir(parents=True, exist_ok=True)
        self.output.mkdir(parents=True, exist_ok=True)
        self.now = 0
        self.machines: dict[str, Machine] = {}
        self.log: list[str] = []
        compile_machine(
            self.build / "tag", firmware / "main.c", firmware / "ghost_protocol.c",
            firmware / "include", "-D__arm__",
        )
        compile_machine(
            self.build / "gateway", ROOT / "support/gateway/main.c",
            REFERENCE / "ghost_protocol.c", REFERENCE / "include",
            f"-DGHOST_TAG_COUNT={tags}", f"-DGHOST_TAG_ID_BASE={sector * tags}",
            f"-DGHOST_SECTOR={sector}",
        )

    def catch_up(self, machine: Machine) -> None:
        """Run a tag from its boot to the present; its flash is then readable."""
        if machine.ran_to == self.now or machine.gateway:
            return
        assert machine.ran_to == machine.boot_ms, "a machine cannot resume after a dump"
        journal = self.build / "machine.flash"
        air = self.build / "machine.air"
        ram = self.build / "machine.ram"
        journal.write_bytes(machine.flash)
        ram.write_bytes(machine.ram)
        air.write_text("")
        done = subprocess.run(
            [str(self.build / "tag"), str(self.now - machine.boot_ms), str(journal), str(air)]
            + [str(word) for word in machine.config[1:]] + [str(ram)],
            check=False, capture_output=True, text=True, errors="replace", timeout=120,
        )
        if done.returncode == 0:
            machine.flash = journal.read_bytes()
            machine.ram = ram.read_bytes()
        elif machine.uart:
            done.stdout += f"FATAL host twin: exit status {done.returncode}\n"
        if machine.uart:
            with machine.uart.open("a") as handle:
                handle.write("*** Booting Zephyr OS (host twin) ***\n" + done.stdout)
        changes = [line.split() for line in air.read_text().splitlines()]
        for index, change in enumerate(changes):
            end = (
                int(changes[index + 1][0]) + machine.boot_ms
                if index + 1 < len(changes)
                else self.now
            )
            machine.air.append((int(change[0]) + machine.boot_ms, end, change[1]))
        machine.ran_to = self.now

    def run_script(self, script: Path) -> None:
        current: Machine | None = None
        for line in script.read_text().splitlines():
            if match := re.fullmatch(r'mach create "(.+)"', line):
                current = Machine(match.group(1))
                current.boot_ms = current.ran_to = self.now
                self.machines[current.name] = current
            elif match := re.fullmatch(r'mach set "(.+)"', line):
                current = self.machines[match.group(1)]
            elif match := re.match(r"sysbus LoadELF @(.+)", line):
                current.gateway = "/gateway/" in match.group(1)
            elif match := re.fullmatch(r"sysbus LoadBinary @/workspace/build/(\S+) 0x(\w+)", line):
                self.catch_up(current)
                data = (self.build / match.group(1)).read_bytes()
                if int(match.group(2), 16) == RAM_BASE:
                    current.ram = data[RAM_PAGE : RAM_PAGE + 4096]
                else:
                    self.poke(current, int(match.group(2), 16), data)
            elif match := re.fullmatch(r"sysbus WriteDoubleWord 0x(\w+) 0x(\w+)", line):
                address, value = (int(text, 16) for text in match.groups())
                if address == 0x100000A4:
                    current.address = value & 0xFFFFFF
                elif address >= CONFIG_BASE and address < CONFIG_BASE + 20:
                    current.config[(address - CONFIG_BASE) // 4] = value
                elif address >= JOURNAL_BASE and address < CONFIG_BASE:
                    self.catch_up(current)
                    self.poke(current, address, value.to_bytes(4, "little"))
            elif match := re.fullmatch(r"ghostAir SetPosition radio (\S+) (\S+) (\S+)", line):
                current.position = tuple(float(text) for text in match.groups())
            elif match := re.fullmatch(r"sysbus.uart0 CreateFileBackend @/workspace/output/(\S+) true", line):
                current.uart = self.output / match.group(1)
                current.uart.write_text("")
            elif match := re.fullmatch(r'emulation RunFor "00:00:(\d+(?:\.\d+)?)"', line):
                self.now += round(float(match.group(1)) * 1000)
            elif line == "machine Reset":
                self.catch_up(current)
                current.boot_ms = current.ran_to = self.now
            elif match := re.fullmatch(r'echo "(.+)"', line):
                self.log.append(match.group(1))
            elif line.startswith('python "') and ("LABKIT-END" in line or "LABKIT-AT" in line):
                pass  # labkit's note in the proof file; the echo after it says the same
            elif match := re.fullmatch(r"sysbus ReadBytes 0x000FD000 8192", line):
                self.catch_up(current)
                self.log.append("[")
                for start in range(0, 8192, 10):
                    self.log.append(
                        ", ".join(f"0x{b:02X}" for b in current.flash[start : start + 10]) + ", "
                    )
                self.log.append("]")
            elif line and not re.match(
                r"(:name:|using |emulation (SetSeed|CreateBLEMedium|SetGlobalQuantum|SetGlobalSerialExecution)|"
                r"ghostAir SetRange|machine LoadPlatform|connector |mach clear|quit$|"
                r"include @/workspace/scripts/journal_writes.py$|journal_(watch|note) |macro reset )", line
            ):
                raise ValueError(f"host twin does not know this script line: {line}")

    @staticmethod
    def poke(machine: Machine, address: int, data: bytes) -> None:
        offset = address - JOURNAL_BASE
        machine.flash = machine.flash[:offset] + data + machine.flash[offset + len(data) :]

    def listen(self) -> None:
        for machine in self.machines.values():
            self.catch_up(machine)
        for gateway in (m for m in self.machines.values() if m.gateway):
            packets = []
            for order, sender in enumerate(m for m in self.machines.values() if not m.gateway):
                if math.dist(sender.position, gateway.position) > RANGE_M:
                    continue
                for start, end, payload in sender.air:
                    packets += [
                        (at, sender.address, payload)
                        for at in range(start + 7 + order, end, ADVERTISING_MS)
                    ]
            path = self.build / f"{gateway.name}.packets"
            path.write_text("".join(f"{at} {who} {data}\n" for at, who, data in sorted(packets)))
            done = subprocess.run(
                [str(self.build / "gateway"), str(self.now + 1), str(path), "-", "0", "0",
                 str(gateway.config[3]), str(gateway.config[4]), "-"],
                check=True, capture_output=True, text=True, timeout=300,
            )
            gateway.uart.write_text(done.stdout)


def run_suite(
    protocol: Path, include: Path, work: Path, *warnings: str, inspect: bool = False,
    level: int = 3,
) -> subprocess.CompletedProcess[str]:
    """The graded host suite: a judge without participant code and its child process.

    A compile error, or with `inspect` a refusal of the object, is returned as it is.
    """
    work.mkdir(parents=True, exist_ok=True)
    obj, judge, child = work / "suite_protocol.o", work / "suite_judge", work / "suite_child"
    built = subprocess.run(
        ["gcc", "-std=c17", "-O2", *(warnings or ["-w"]), "-I", str(include),
         "-c", str(protocol), "-o", str(obj)],
        check=False, capture_output=True, text=True,
    )
    if built.returncode:
        return built
    if inspect:
        verdict = subprocess.run(
            ["bash", "-c", 'source "$1"; inspect_participant_object "$2" "$3"', "inspect",
             str(SCRIPTS / "inspect_object.sh"), str(obj), str(protocol.parent)],
            check=False, capture_output=True, text=True,
        )
        if verdict.returncode:
            return verdict
    strict = ["gcc", "-std=gnu17", "-O2", "-Wall", "-Wextra", "-Werror"]
    # The judge gets the header of the reference tree, as the image gives it its own.
    for command in (
        [*strict, "-I", str(REFERENCE / "include"), str(SUITE / "test_protocol_contract.c"),
         str(SUITE / "suite_judge.c"), "-o", str(judge)],
        [*strict, "-I", str(include), str(obj), str(SUITE / "suite_child.c"), "-o", str(child)],
    ):
        subprocess.run(command, check=True, capture_output=True, text=True)
    return subprocess.run(
        [str(judge), str(child)], check=False, capture_output=True, text=True,
        errors="replace", timeout=300, env=os.environ | {"GHOSTTAG_LEVEL": str(level)},
    )


def record_ending(output: Path, script: Path, **changed: object) -> None:
    """renode-run.json as labkit.resc writes it, read from the log with labkit's own rule."""
    sys.path.insert(0, str(LABKIT))
    from labkit import resc

    log = output / "renode.log"
    if "proof" in inspect.signature(resc._end_reached).parameters:  # labkit after 1.6.0
        end = resc._end_reached(script, log, output / "no-proof-file")
        reached, planned = end["end_reached"], end["planned_seconds"]
    else:  # older labkit
        reached, planned = resc._end_reached(script, log)
    run = {
        "exit_code": 0, "wall_seconds": 1.0, "cpu_seconds": 1.0, "cpu_budget_seconds": 960.0,
        "timed_out": False, "cpu_exceeded": False, "end_reached": reached, "planned_seconds": planned,
    }
    (output / "renode-run.json").write_text(json.dumps(run | changed))


def run_twin(
    firmware: Path,
    work: Path,
    *,
    sector: int = 0,
    tags: int = 6,
    seconds: int = 8,
    field_history: int = 1,
    suite: bool = True,
    level: int = 3,
    cut_keeps_ram: int = 0,
) -> dict:
    """Run one swarm and return validation.json; the logs are in work/output."""
    twin = Twin(work, firmware, tags, sector)
    env = os.environ | {
        "TAG_COUNT": str(tags),
        "SECTOR_INDEX": str(sector),
        "SIMULATION_SECONDS": str(seconds),
        "FIELD_HISTORY": str(field_history),
        "GHOSTTAG_LEVEL": str(level),
        "POWER_CUT_KEEPS_RAM": str(cut_keeps_ram),
        "COUNT_JOURNAL_WRITES": "0",  # Renode's watchpoints; tests/test_journal_writes.py
        "RESC_OUTPUT": str(twin.build / "ghosttag.resc"),
        "OUTPUT_DIR": str(twin.output),
        "LABKIT_DIR": str(LABKIT),
    }
    subprocess.run(
        [sys.executable, str(SCRIPTS / "generate_swarm_resc.py")],
        check=True, capture_output=True, text=True, env=env,
    )
    twin.run_script(twin.build / "ghosttag.resc")
    twin.listen()
    (twin.output / "renode.log").write_text("\n".join(twin.log) + "\n")
    record_ending(twin.output, twin.build / "ghosttag.resc")
    (twin.output / "firmware-built.txt").write_text("")
    if suite:
        done = run_suite(
            firmware / "ghost_protocol.c", firmware / "include", twin.build, level=level
        )
        status, log = done.returncode, done.stdout
        (twin.output / "protocol-tests.status").write_text(f"{status}\n")
        (twin.output / "protocol-tests.log").write_text(log)
    subprocess.run(
        [sys.executable, str(SCRIPTS / "validate_swarm.py")],
        check=False, capture_output=True, text=True, env=env,
    )
    return json.loads((twin.output / "validation.json").read_text())


def patched_reference(patch: Path, target: Path) -> Path:
    shutil.copytree(REFERENCE, target)
    subprocess.run(
        ["patch", "-p1", "-s", "-d", str(target), "-i", str(patch.resolve())],
        check=True, capture_output=True, text=True,
    )
    return target


def failed_checks(validation: dict) -> list[str]:
    return [
        check_id(check["label"])
        for check in validation["checks"]
        if check["passed"] is not True
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("firmware", type=Path, nargs="?", default=REFERENCE)
    parser.add_argument("--sector", type=int, default=0)
    parser.add_argument("--tags", type=int, default=6)
    parser.add_argument("--seconds", type=int, default=8)
    parser.add_argument("--field-history", type=int, default=1)
    parser.add_argument("--patch", type=Path, help="apply this patch to the reference")
    parser.add_argument("--keep", type=Path, help="work directory to keep")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ghosttag-host-twin-") as tmp:
        work = args.keep or Path(tmp) / "run"
        firmware = args.firmware
        if args.patch:
            firmware = patched_reference(args.patch, Path(tmp) / "patched")
        validation = run_twin(
            firmware, work, sector=args.sector, tags=args.tags, seconds=args.seconds,
            field_history=args.field_history,
        )
    for check in validation["checks"]:
        word = {True: "PASS", False: "FAIL", None: "NOT JUDGED"}[check["passed"]]
        print(f"[{word}] {check['label']}: {check['detail']}")
    print(f"HOST_TWIN passed={int(validation['passed'])} void={int(validation['void'])}")
    return 3 if validation["void"] else 0 if validation["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
