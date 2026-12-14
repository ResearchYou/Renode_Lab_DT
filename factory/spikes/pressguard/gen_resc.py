#!/usr/bin/env python3
"""Write the Renode script of one PressGuard spike run.

    gen_resc.py --experiment base --quantum-us 100 --seconds 5 --stop 6 \\
        --elf /tmp/b/zephyr/zephyr.elf --out-dir /tmp/p/results/base_100us_s5

Machines: n0 channel A, n1 channel B (one ELF, role words 0x0A and 0x0B written
after LoadELF), n2 plant, n3 network, n4 HMI. Hubs ``plantnet`` (usart1 of n2
and n3) and ``cellnet`` (usart3 of n0, n1, n3, usart1 of n4). Every USART2 goes to a
log file. The script runs ``seconds`` of virtual time, halts or pauses or resets
n1 at ``--halt-at``, and quits at ``--stop``; the nodes stop themselves there.

--machines leaves out every machine it does not name, and every hub port that
names one. With --samples/--sample-machine/--monitor the run is cut into
``samples``-second pieces and the monitor script (written to --monitor) reads
that machine's PC after each piece; Renode's console will not run ``emulation
RunFor`` from an included file, so that script calls ``/bin/sh sh spike.resc``
for the rest. Map the PCs with ``arm-zephyr-eabi-addr2line -f -e zephyr.elf``.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from labkit.resc import Resc

PLATFORM = "platforms/boards/stm32f4_discovery-kit.repl"
ROLE_ADDR = 0x080FC000
MAIN_ADDR = "<main>"
EXP_SHIFT = 8

# Role bits, SPEC section 2.
ROLE_A = 0x0A
ROLE_B = 0x0B
ROLE_PLANT = 0x02
ROLE_NETWORK = 0x03
ROLE_HMI = 0x04
MACHINES = ("n0", "n1", "n2", "n3", "n4")

SPIKE_PATH = "spike.resc"  # where the run is started; the samples continue after it
SNAPSHOT = "after.sp"  # the machines are printed after the spike script, not run
EXPERIMENTS = {"base": 0, "halt": 0, "pause": 0, "reset": 0, "inject": 1, "identity": 0}
HALT_MODES = {"halt": "cpu IsHalted true", "pause": "machine Pause", "reset": "machine Reset",
              "identity": "sysbus WriteDoubleWord 0x{addr:08X} 0x0000000A"}


def role_word(role: int, experiment: int) -> int:
    """Low byte is the role, bits 8-15 the experiment."""
    return (role & 0xFF) | ((experiment & 0xFF) << EXP_SHIFT)


def picked(machines: tuple[str, ...] | None, name: str) -> bool:
    return machines is None or name in machines


def build_script(experiment: str, quantum_us: float, seconds: float, stop: float, halt_at: float | None,
                 elf: Path, out_dir: Path, pin_cpu: bool, role_words: bool = False,
                 machines: tuple[str, ...] | None = None) -> Resc:
    script = Resc()
    script.comment(f"pressguard spike: experiment {experiment}, quantum {quantum_us} us, {seconds} virtual s, "
                   f"stop at {stop} s")
    if machines is not None:
        script.comment(f"machines: {' '.join(machines)}")
    if halt_at is not None:
        script.comment(f"n1 {HALT_MODES[experiment].format(addr=ROLE_ADDR)} at {halt_at} virtual s")
    roles = (ROLE_A, ROLE_B, ROLE_PLANT, ROLE_NETWORK, ROLE_HMI)
    for name, role in zip(MACHINES, roles):
        if not picked(machines, name):
            continue
        script.mach_create(name)
        script.mach_set(name)
        script.platform(PLATFORM)
        # The kit's .repl clocks SysTick at 72 MHz while Zephyr's stm32f4_disco
        # assumes 168 MHz; at 72 MHz every t_us would be virtual time * 72/168.
        script.raw("sysbus.nvic Frequency 168000000")
        script.load_elf(str(elf))
        word = os.environ.get(f"PS_WORD_{name}") or str(role_word(role, EXPERIMENTS[experiment]))
        script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} 0x{int(word, 0):08X}")
        if os.environ.get("PS_PROBE") == "1":
            script.uart_file("usart2", str(out_dir / f"probe.{name}.log"))
        script.uart_file("usart2", str(out_dir / f"{name}.log"))
        # A UART without a backend drops what it sends, and Zephyr waits in
        # z_impl_uart_poll_out until that shows in the status register.
        script.uart_file("usart3", str(out_dir / f"{name}.usart3.log"))
        script.uart_file("usart1", str(out_dir / f"{name}.usart1.log"))
    script.uart_hub("plantnet", [(name, "usart1") for name in ("n2", "n3") if picked(machines, name)])
    # The firmware's lines (frames.c, frames_init): the channels and the network node talk on
    # usart3, the plant and the HMI on usart1, the network node's second line is usart1. A
    # USART joins one hub only, so the channels' crosslink frames share cellnet.
    script.uart_hub("cellnet", [(name, "usart3") for name in ("n0", "n1", "n3") if picked(machines, name)] +
                    ([("n4", "usart1")] if picked(machines, "n4") else []))
    if role_words:
        script.comment("identity: every machine gets its .repl-initial word back (0xFFFFFFFF)")
        for name in MACHINES:
            if not picked(machines, name):
                continue
            script.mach_set(name)
            script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} 0xFFFFFFFF")
    if pin_cpu:
        # a stated speed also shows in Renode's own output
        script.raw("cpu PerformanceInMips 168000000")
    script.serial_execution()
    script.quantum(quantum_us / 1_000_000)
    if halt_at is not None and experiment == "reset":
        script.mach_set("n1")
        script.run_for(halt_at)
        script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} 0x{role_word(0x0C, EXPERIMENTS[experiment]):08X}")
        script.raw(HALT_MODES[experiment].format(addr=ROLE_ADDR))
        script.run_for(stop - halt_at)
    elif halt_at is not None:
        script.mach_set("n1")
        script.run_for(halt_at)
        script.mach_set("n1")
        script.raw(HALT_MODES[experiment].format(addr=ROLE_ADDR))
        script.run_for(stop - halt_at)
    else:
        script.run_for(stop)
    script.quit()
    return script


def command_lines(samples: float, stop: float, machine: str) -> list[str]:
    """The spike script, a snapshot of it, then one PC read per sample after the run.

    Renode's console runs a script file only in pieces: ``emulation RunFor`` typed at the
    console drives the machines, the same command from an included file does not. The
    spike script quits before the samples, so a snapshot is saved right after it with no
    further run, and the PCs are read from the loaded state that is then saved."""
    lines = [f"include @{SPIKE_PATH}", f"snapshot Save @{SNAPSHOT}"]
    at = 0.0
    while at + samples < stop:
        at += samples
        lines += [f'emulation RunFor "{samples}"', f'mach set "{machine}"', "sysbus.cpu PC"]
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--experiment", required=True, choices=sorted(EXPERIMENTS))
    parser.add_argument("--quantum-us", type=float, required=True)
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--stop", type=float)
    parser.add_argument("--halt-at", type=float)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--pin-cpu", action="store_true")
    parser.add_argument("--role-words", action="store_true",
                        help="give every machine the .repl word back before the run")
    parser.add_argument("--machines", help="comma-separated n0..n4 to create; default all")
    parser.add_argument("--samples", type=float, help="print only PC sampling, this many s apart")
    parser.add_argument("--sample-machine", help="machine whose PC is sampled, e.g. n3")
    parser.add_argument("--monitor", type=Path, help="where the console script for --samples is written")
    args = parser.parse_args()

    if args.quantum_us <= 0:
        parser.error("--quantum-us must be positive")
    if args.seconds <= 0:
        parser.error("--seconds must be positive")
    if (args.samples is None) != (args.sample_machine is None) or (args.monitor is None) != (args.samples is None):
        parser.error("--samples, --sample-machine and --monitor go together")
    if args.samples is not None and not 0 < args.samples < args.seconds:
        parser.error("--samples must lie inside the run")
    if args.sample_machine is not None and args.sample_machine not in MACHINES:
        parser.error(f"--sample-machine must be one of {', '.join(MACHINES)}")
    stop = args.stop if args.stop is not None else args.seconds + 1.0
    if stop <= args.seconds:
        parser.error("--stop must come after --seconds")
    if args.experiment in HALT_MODES:
        if args.halt_at is None:
            parser.error(f"--experiment {args.experiment} needs --halt-at")
        if not 0 < args.halt_at < args.seconds:
            parser.error("--halt-at must lie inside the run")
    if not args.elf.is_file():
        parser.error(f"no ELF at {args.elf}")
    only = tuple(args.machines.split(",")) if args.machines else None
    if only is not None:
        unknown = [name for name in only if name not in MACHINES]
        if unknown:
            parser.error(f"unknown machine(s) {', '.join(unknown)}")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    script = build_script(args.experiment, args.quantum_us, args.seconds, stop, args.halt_at,
                          args.elf.resolve(), args.out_dir.resolve(), args.pin_cpu, args.role_words, only)
    script.write(args.out_dir / "spike.resc")
    if args.samples is not None:
        args.monitor.write_text("\n".join(command_lines(args.samples, stop, args.sample_machine)) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())