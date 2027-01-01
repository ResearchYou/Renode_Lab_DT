#!/usr/bin/env python3
"""Generate the per-run plan pages, the Renode script and the power-cut hook of CarpatSat.

    gen_resc.py --seed 1 --level 1 --out OUT --headers-only
    gen_resc.py --seed 1 --level 1 --out OUT --obc-elf OBC.elf [--bus-elf B.elf] [--radio-elf R.elf]

The bus and the radio read their plan from a binary page that the script loads into their MRAM bank
before the first instruction, so their ELFs are the same for every seed; only the scripted smoke OBC
compiles a plan.h.  The full form writes OUT/run.resc with three STM32F4 kit
machines on one LabSTMCAN hub (the reset macro and hook of the cs01 spike), the MRAM configuration
page (key, last counter, last sequence count) on the obc machine before its first boot, the two
power cuts on level 2 anchored to the radio's ANS/REL lines, and OUT/cs_hook.py.  Logs land in
OUT/bus.log, OUT/radio.log, OUT/obc.log and OUT/driver.log.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODEL_DIR = ROOT / "trusted" / "model"
for _d in (MODEL_DIR, HERE):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

try:
    from labkit.resc import Resc, ram_fill
except ImportError:  # local host run of the generator without the hub on PYTHONPATH
    for _p in ("/opt/labkit", str(Path.home() / "Renode_Lab_DT-factory/factory/kit")):
        if _p not in sys.path:
            sys.path.append(_p)
    from labkit.resc import Resc, ram_fill

import plan_page  # noqa: E402
from cs_plan import MRAM, MRAM_CFG_MAGIC, Plan, draw  # noqa: E402

QUANTUM_S = 0.0001
SYSTICK_HZ = 168_000_000
CAN1_MCR = 0x40006400
EXTRA_S = 0.3
# Ten slices, each a whole number of the 100 us global quantum, with a pace mark after each
# but the last. Only obc runs the participant's program, so only its instructions are counted.
MARKS = 10
BUSY_MACHINES = ("obc",)


def write_headers(plan: Plan, out_dir: Path) -> None:
    """Write plan.h of the scripted smoke OBC under out_dir/plan/obc."""
    frames = []
    for f in plan.smoke_frames:
        frames.append(f"  {{{f['t_ms']}u, {f['bits']}u}}")
    smoke = f"""#ifndef CS_PLAN_OBC_H
#define CS_PLAN_OBC_H
#include <stdint.h>
#define CS_SEED {plan.seed}u
#define CS_LEVEL {plan.level}u
#define CS_END_MS {plan.end_ms}u
#define CS_SMOKE_COUNT {len(plan.smoke_frames)}u
struct cs_smoke_frame {{
\tuint32_t t_ms;
\tuint8_t bits;
}};
static const struct cs_smoke_frame cs_smoke[CS_SMOKE_COUNT] = {{
{",".join(chr(10) + c for c in frames).lstrip()}
}};
#endif
"""
    d = out_dir / "plan" / "obc"
    d.mkdir(parents=True, exist_ok=True)
    (d / "plan.h").write_text(smoke, encoding="utf-8")


def write_pages(plan: Plan, out_dir: Path) -> dict[str, Path]:
    """The binary plan pages of the trusted nodes (trusted/node/include/plan_page.h)."""
    paths = {}
    for node, page in (("bus", plan_page.bus_page), ("radio", plan_page.radio_page)):
        paths[node] = out_dir / f"plan_{node}.bin"
        paths[node].write_bytes(page(plan))
    return paths


def config_word_lines(plan: Plan) -> list[str]:
    """The MRAM configuration page at 0x60000000: magic, key[16], last_counter, last_seq."""
    key = plan.key
    values = [
        MRAM_CFG_MAGIC,
        int.from_bytes(key[0:4], "little"),
        int.from_bytes(key[4:8], "little"),
        int.from_bytes(key[8:12], "little"),
        int.from_bytes(key[12:16], "little"),
        plan.last_counter & 0xFFFFFFFF,
        (plan.last_seq & 0xFFFF),
        0,
    ]
    base = MRAM["cfg"]
    return [f"sysbus WriteDoubleWord 0x{base + 4 * i:08X} 0x{v:08X}" for i, v in enumerate(values)]


def write_meta(plan: Plan, out_dir: Path) -> None:
    (out_dir / "meta.json").write_text(json.dumps({
        "seed": plan.seed, "level": plan.level, "end_ms": plan.end_ms, "t0_ms": plan.t0_ms,
        "phases": plan.phases, "flips": plan.flips,
    }, indent=2) + "\n", encoding="utf-8")
    (out_dir / "plan.json").write_text(json.dumps(plan.to_dict(), indent=2) + "\n",
                                       encoding="utf-8")


def prepare_platform(out_dir: Path, model_src: Path) -> tuple[Path, Path]:
    """Copy and rename the board/platform files so CAN.LabSTMCAN replaces CAN.STMCAN."""
    lab_dir = out_dir / "lab"
    lab_dir.mkdir(parents=True, exist_ok=True)
    renode_dir = Path(shutil.which("renode") or "/opt/renode").resolve().parent
    cpus = renode_dir / "platforms/cpus"
    boards = renode_dir / "platforms/boards"
    stm32f4 = (cpus / "stm32f4.repl").read_text()
    stm32f4_lab = lab_dir / "stm32f4-lab.repl"
    stm32f4_lab.write_text(stm32f4.replace("CAN.STMCAN", "CAN.LabSTMCAN"))
    for board in boards.glob("stm32f4_discovery*.repl"):
        text = board.read_text()
        text = text.replace('"platforms/cpus/stm32f4.repl"', f'"{stm32f4_lab}"')
        (lab_dir / board.name).write_text(text)
    kit = lab_dir / "stm32f4_discovery-kit.repl"
    if not kit.is_file():
        raise SystemExit(f"stm32f4 discovery kit board not found under {boards}")
    shutil.copyfile(kit, lab_dir / "board.repl")
    model = lab_dir / "LabSTMCAN.cs"
    shutil.copyfile(model_src, model)
    return lab_dir / "board.repl", model


def hook_config(out_dir: Path, plan: Plan) -> str:
    """cs_hook_cfg.py: what the power-cut hook (cs_hook.py) needs of this run."""
    log = str((out_dir / "driver.log").resolve())
    flips = {f["cut"]: (f["which"], f["bit"]) for f in plan.flips}
    copies = {"A": MRAM["copy_a"], "B": MRAM["copy_b"]}
    return ("# Generated by gen_resc.py.\n"
            f"FLIPS = {flips!r}\nCOPIES = {copies!r}\nLOG_PATH = {log!r}\n")


def build_script(plan: Plan, bus_elf: Path, radio_elf: Path, obc_elf: Path, out_dir: Path,
                 board: Path, model: Path, pages: dict[str, Path]) -> str:
    script = Resc()
    script.comment(f"CarpatSat seed {plan.seed} level {plan.level}, {plan.end_ms / 1000.0:g} virtual s")
    script.include(str(model))
    fill = ram_fill(out_dir)
    for name, elf in (("bus", bus_elf), ("radio", radio_elf), ("obc", obc_elf)):
        script.mach_create(name).mach_set(name).platform(str(board))
        # The board has no writable ROM banks; fsmcBank1 stays: all three nodes use it as MRAM
        # (the bus and radio plan pages and the OBC configuration page and records).
        script.raw("sysbus Unregister sysbus.rom1")
        script.raw("sysbus Unregister sysbus.rom2")
        script.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
        script.load_elf(str(elf))
        # A reset of the chip starts the firmware from flash again, with the NVIC at this script's
        # rate. The reset macro also keeps the CAN controller and the two RAM fills: the level 2
        # power cut is a machine Reset from cs_hook, and commit 2ac7fe43 cleared the whole 256 KiB
        # of Renode's SRAM (and the 64 KiB CCM) on it, so no record can survive in RAM.
        after = [f"sysbus.nvic Frequency {SYSTICK_HZ}",
                 f"sysbus WriteDoubleWord 0x{CAN1_MCR:08X} 0x10000", *fill]
        script.raw('macro reset "sysbus.cpu VectorTableOffset 0x08000000; '
                   + "; ".join(after) + '"')
        script.raw("runMacro $reset")
        if name == "obc":
            for line in config_word_lines(plan):
                script.raw(line)
        else:                               # the plan of this run, before the first instruction
            script.raw(f"sysbus LoadBinary @{pages[name]} 0x{plan_page.ADDRESS:08X}")
        script.uart_file("usart2", str(out_dir / f"{name}.log"))
    script.serial_execution()
    script.can_hub("hub", [("bus", "can1"), ("radio", "can1"), ("obc", "can1")])
    script.raw("logLevel 3")
    script.quantum(QUANTUM_S)
    script.lift_realtime_hold()
    script.raw(f'python "import sys; sys.path.insert(0, {str(out_dir.resolve())!r})"')
    script.raw('python "import cs_hook, cs_hook_cfg"')
    script.mach_set("radio")
    script.raw('python "cs_hook.start(monitor, cs_hook_cfg.FLIPS, cs_hook_cfg.COPIES, '
               'cs_hook_cfg.LOG_PATH)"')
    for name in ("1", "2"):
        script.raw(f'sysbus.usart2 AddLineHook "ANS n={name} " '
                   f'"import cs_hook; cs_hook.hook_line(line)"')
        script.raw(f'sysbus.usart2 AddLineHook "REL n={name} " '
                   f'"import cs_hook; cs_hook.hook_line(line)"')
    script.run_for(plan.end_ms / 1000.0 + EXTRA_S, marks=MARKS, busy=BUSY_MACHINES)
    script.raw('python "cs_hook.finish()"')
    script.finish()
    return script.text()


def generate(seed: int, level: int, out_dir: Path, obc_elf: Path, bus_elf: Path,
             radio_elf: Path) -> Path:
    plan = draw(seed, level)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_headers(plan, out_dir)
    write_meta(plan, out_dir)
    for elf, name in ((bus_elf, "bus"), (radio_elf, "radio"), (obc_elf, "obc")):
        if not elf.is_file():
            raise SystemExit(f"no {name} ELF at {elf}")
    model_src = ROOT / "trusted" / "renode" / "LabSTMCAN.cs"
    board, model = prepare_platform(out_dir, model_src)
    resc = out_dir / "run.resc"
    resc.write_text(build_script(plan, bus_elf.resolve(), radio_elf.resolve(), obc_elf.resolve(),
                                 out_dir.resolve(), board, model, write_pages(plan, out_dir.resolve())),
                    encoding="utf-8")
    shutil.copyfile(HERE / "cs_hook.py", out_dir / "cs_hook.py")
    (out_dir / "cs_hook_cfg.py").write_text(hook_config(out_dir, plan), encoding="utf-8")
    (out_dir / "driver.log").write_text("", encoding="utf-8")
    return resc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="CarpatSat scenario generator (plan pages and .resc).")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--obc-elf", type=Path)
    ap.add_argument("--bus-elf", type=Path)
    ap.add_argument("--radio-elf", type=Path)
    ap.add_argument("--headers-only", action="store_true",
                    help="only write the pages, the smoke plan.h, plan.json and meta.json (no ELFs needed)")
    args = ap.parse_args(argv)
    out = args.out.resolve()
    if args.headers_only:
        plan = draw(args.seed, args.level)
        out.mkdir(parents=True, exist_ok=True)
        write_headers(plan, out)
        write_pages(plan, out)
        write_meta(plan, out)
        print(out)
        return 0
    if args.obc_elf is None:
        ap.error("--obc-elf is required unless --headers-only")
    bus_elf = args.bus_elf or (out / "bus.elf")
    radio_elf = args.radio_elf or (out / "radio.elf")
    resc = generate(args.seed, args.level, out, args.obc_elf, bus_elf, radio_elf)
    print(resc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
